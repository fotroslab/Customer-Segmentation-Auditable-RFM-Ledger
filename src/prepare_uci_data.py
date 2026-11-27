"""Download, verify, and aggregate the public UCI Online Retail dataset (ID 352, CC BY 4.0)
into reproducible invoice-grain transaction CSV files for R01 Excel RFM segmentation.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

UCI_ZIP_URL = "https://archive.ics.uci.edu/static/public/352/online+retail.zip"
UCI_DATASET_PAGE = "https://archive.ics.uci.edu/dataset/352/online+retail"
UCI_DOI = "10.24432/C5BW33"
UCI_LICENSE = "Creative Commons Attribution 4.0 International (CC BY 4.0)"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def ensure_raw_uci_files(raw_dir: Path, tmp_cache_dir: Path | None = None) -> tuple[Path, Path]:
    raw_dir.mkdir(parents=True, exist_ok=True)
    zip_path = raw_dir / "online_retail.zip"
    xlsx_path = raw_dir / "Online Retail.xlsx"

    if tmp_cache_dir is not None:
        cached_zip = tmp_cache_dir / "online_retail.zip"
        cached_xlsx = tmp_cache_dir / "Online Retail.xlsx"
        if not zip_path.exists() and cached_zip.exists():
            shutil.copy2(cached_zip, zip_path)
        if not xlsx_path.exists() and cached_xlsx.exists():
            shutil.copy2(cached_xlsx, xlsx_path)

    if not zip_path.exists():
        urllib.request.urlretrieve(UCI_ZIP_URL, zip_path)

    if not xlsx_path.exists():
        with zipfile.ZipFile(zip_path, "r") as zf:
            zf.extract("Online Retail.xlsx", raw_dir)

    return zip_path, xlsx_path


def build_invoice_transactions(
    project_root: Path,
    tmp_cache_dir: Path | None = Path("/tmp/uci_check"),
    force: bool = False,
) -> dict:
    outputs = [
        project_root / "data" / "processed" / "transactions_full_2010_2011.csv",
        project_root / "data" / "processed" / "transactions_baseline_2011_11.csv",
        project_root / "data" / "processed" / "transactions_batch_2011_12.csv",
        project_root / "data" / "data_manifest.json",
    ]
    existing = [path for path in outputs if path.exists()]
    if existing and not force:
        raise FileExistsError("Processed outputs already exist. Back them up and use --force to replace them.")
    config_path = project_root / "config" / "rfm_rules.json"
    with config_path.open("r", encoding="utf-8") as f:
        rules = json.load(f)

    raw_dir = project_root / "data" / "raw"
    proc_dir = project_root / "data" / "processed"
    proc_dir.mkdir(parents=True, exist_ok=True)

    zip_path, xlsx_path = ensure_raw_uci_files(raw_dir, tmp_cache_dir=tmp_cache_dir)



    raw_df = pd.read_excel(
        xlsx_path,
        dtype={"InvoiceNo": str, "StockCode": str, "CustomerID": str, "Country": str},
    )

    raw_line_count = int(len(raw_df))
    raw_df["InvoiceNo"] = raw_df["InvoiceNo"].astype(str).str.strip()
    raw_df["StockCode"] = raw_df["StockCode"].astype(str).str.strip()
    raw_df["Country"] = raw_df["Country"].fillna("Unspecified").astype(str).str.strip()
    raw_df["InvoiceDate"] = pd.to_datetime(raw_df["InvoiceDate"])


    cust_series = raw_df["CustomerID"].where(raw_df["CustomerID"].notna(), None)
    cust_clean = cust_series.map(
        lambda x: f"CUST-{str(x).split('.')[0].strip()}" if x is not None and str(x).strip() != "" else ""
    )
    raw_df["customer_key"] = cust_clean

    raw_gross_all_lines = round(float((raw_df["Quantity"] * raw_df["UnitPrice"]).sum()), 2)


    dedup_cols = ["InvoiceNo", "StockCode", "Description", "Quantity", "InvoiceDate", "UnitPrice", "customer_key", "Country"]
    dedup_df = raw_df.drop_duplicates(subset=dedup_cols).copy()
    exact_dup_lines_removed = raw_line_count - int(len(dedup_df))

    non_merch_codes = set(rules["non_merchandise_stock_codes"])
    dedup_df["is_non_merch"] = dedup_df["StockCode"].isin(non_merch_codes)
    unrounded = dedup_df["Quantity"] * dedup_df["UnitPrice"]
    fractional_penny_rows = int((((unrounded * 100) - (unrounded * 100).round()).abs() > 1e-8).sum())
    dedup_df["line_amount"] = unrounded.round(2)
    dedup_df["merch_line_amount"] = dedup_df["line_amount"].where(~dedup_df["is_non_merch"], 0.0)
    dedup_df["non_merch_line_amount"] = dedup_df["line_amount"].where(dedup_df["is_non_merch"], 0.0)
    dedup_df["is_merch_line"] = (~dedup_df["is_non_merch"]).astype(int)
    dedup_df["purchase_date"] = dedup_df["InvoiceDate"].dt.strftime("%Y-%m-%d")



    for field in ("customer_key", "purchase_date", "Country"):
        conflicts = dedup_df.groupby("InvoiceNo")[field].nunique(dropna=False)
        if (conflicts > 1).any():
            raise ValueError(f"Invoice-level {field} conflict; investigate before aggregation.")

    dedup_gross_total = round(float(dedup_df["line_amount"].sum()), 2)


    inv = (
        dedup_df.groupby("InvoiceNo", sort=True, as_index=False)
        .agg(
            customer_key=("customer_key", "first"),
            purchase_date=("purchase_date", "first"),
            net_amount=("merch_line_amount", lambda s: round(float(s.sum()), 2)),
            gross_invoice_amount=("line_amount", lambda s: round(float(s.sum()), 2)),
            non_merch_amount=("non_merch_line_amount", lambda s: round(float(s.sum()), 2)),
            line_item_count=("StockCode", "count"),
            merch_line_count=("is_merch_line", "sum"),
            country=("Country", "first"),
        )
        .rename(columns={"InvoiceNo": "transaction_id"})
    )

    inv["currency"] = rules["default_reporting_currency"]
    inv["return_flag"] = inv["transaction_id"].str.startswith("C") | (inv["net_amount"] < 0)

    def classify_txn_type(row: pd.Series) -> str:
        tid = str(row["transaction_id"])
        if tid.startswith("A"):
            return "BAD_DEBT_ADJUSTMENT"
        if int(row["merch_line_count"]) == 0:
            return "NON_MERCH_ONLY"
        if float(row["net_amount"]) == 0.0:
            return "ZERO_VALUE_ADJUSTMENT"
        if bool(row["return_flag"]) or float(row["net_amount"]) < 0:
            return "MERCH_RETURN"
        return "MERCH_SALE"

    inv["txn_type"] = inv.apply(classify_txn_type, axis=1)

    ordered_cols = [
        "transaction_id",
        "customer_key",
        "purchase_date",
        "net_amount",
        "currency",
        "return_flag",
        "gross_invoice_amount",
        "non_merch_amount",
        "line_item_count",
        "merch_line_count",
        "txn_type",
        "country",
    ]
    inv = inv[ordered_cols].sort_values(["purchase_date", "transaction_id"]).reset_index(drop=True)

    baseline_cutoff = rules["default_as_of_date"]
    baseline_df = inv[inv["purchase_date"] <= baseline_cutoff].reset_index(drop=True)
    batch_dec_df = inv[inv["purchase_date"] > baseline_cutoff].reset_index(drop=True)

    full_csv = proc_dir / "transactions_full_2010_2011.csv"
    base_csv = proc_dir / "transactions_baseline_2011_11.csv"
    batch_csv = proc_dir / "transactions_batch_2011_12.csv"

    inv.to_csv(full_csv, index=False, float_format="%.2f")
    baseline_df.to_csv(base_csv, index=False, float_format="%.2f")
    batch_dec_df.to_csv(batch_csv, index=False, float_format="%.2f")

    manifest = {
        "dataset_name": "UCI Online Retail (Dataset ID 352)",
        "creator": "Daqing Chen, London South Bank University",
        "source_url": UCI_DATASET_PAGE,
        "download_url": UCI_ZIP_URL,
        "doi": UCI_DOI,
        "license": UCI_LICENSE,
        "snapshot_date_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "raw_archive": {
            "filename": "online_retail.zip",
            "size_bytes": os.path.getsize(zip_path),
            "sha256": sha256_file(zip_path),
        },
        "raw_workbook": {
            "filename": "Online Retail.xlsx",
            "size_bytes": os.path.getsize(xlsx_path),
            "sha256": sha256_file(xlsx_path),
            "raw_line_rows": raw_line_count,
            "raw_gross_sum_gbp": raw_gross_all_lines,
            "exact_duplicate_line_rows_removed": exact_dup_lines_removed,
            "deduplicated_line_rows": int(len(dedup_df)),
            "fractional_penny_line_rows_rounded_to_pence": fractional_penny_rows,
            "deduplicated_gross_sum_gbp": dedup_gross_total,
        },
        "processed_files": {
            "transactions_full_2010_2011.csv": {
                "rows": int(len(inv)),
                "date_min": str(inv["purchase_date"].min()),
                "date_max": str(inv["purchase_date"].max()),
                "merch_net_sum_gbp": round(float(inv["net_amount"].sum()), 2),
                "gross_invoice_sum_gbp": round(float(inv["gross_invoice_amount"].sum()), 2),
                "non_merch_sum_gbp": round(float(inv["non_merch_amount"].sum()), 2),
                "sha256": sha256_file(full_csv),
            },
            "transactions_baseline_2011_11.csv": {
                "rows": int(len(baseline_df)),
                "date_min": str(baseline_df["purchase_date"].min()),
                "date_max": str(baseline_df["purchase_date"].max()),
                "merch_net_sum_gbp": round(float(baseline_df["net_amount"].sum()), 2),
                "gross_invoice_sum_gbp": round(float(baseline_df["gross_invoice_amount"].sum()), 2),
                "sha256": sha256_file(base_csv),
            },
            "transactions_batch_2011_12.csv": {
                "rows": int(len(batch_dec_df)),
                "date_min": str(batch_dec_df["purchase_date"].min()),
                "date_max": str(batch_dec_df["purchase_date"].max()),
                "merch_net_sum_gbp": round(float(batch_dec_df["net_amount"].sum()), 2),
                "gross_invoice_sum_gbp": round(float(batch_dec_df["gross_invoice_amount"].sum()), 2),
                "sha256": sha256_file(batch_csv),
            },
        },
    }

    manifest_path = project_root / "data" / "data_manifest.json"
    with manifest_path.open("w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)

    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Prepare invoice-grain CSVs from the public UCI dataset.")
    parser.add_argument("--force", action="store_true", help="Replace existing processed outputs after backup.")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    info = build_invoice_transactions(root, force=args.force)
    print(json.dumps(info["processed_files"], indent=2))
