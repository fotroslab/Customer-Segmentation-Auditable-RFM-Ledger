from __future__ import annotations

import argparse
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
FILES = {
    "START_HERE.txt": "docs/CLIENT_START_HERE.txt",
    "RFM_Project_Walkthrough.pdf": "docs/RFM_Project_Walkthrough.pdf",
    "RFM_Project_Walkthrough_Cover.png": "assets/project_walkthrough_cover.png",
    "RFM_Portfolio_Report.pdf": "docs/RFM_Portfolio_Report.pdf",
    "RFM_Portfolio_Preview.png": "assets/portfolio_report_page1.png",
    "Website/index.html": "docs/index.html",
    "workbook/excel_rfm.xlsx": "workbook/excel_rfm.xlsx",
    "workbook/excel_rfm_refreshed_snapshot.xlsx": "workbook/excel_rfm_refreshed_snapshot.xlsx",
    "config/rfm_rules.json": "config/rfm_rules.json",
    "data/DATA_PROVENANCE_AND_LICENSE.md": "data/DATA_PROVENANCE_AND_LICENSE.md",
    "data/data_manifest.json": "data/data_manifest.json",
    "data/processed/transactions_baseline_2011_11.csv": "data/processed/transactions_baseline_2011_11.csv",
    "data/processed/transactions_batch_2011_12.csv": "data/processed/transactions_batch_2011_12.csv",
    "data/processed/transactions_full_2010_2011.csv": "data/processed/transactions_full_2010_2011.csv",
    "docs/CASE_STUDY.md": "docs/CASE_STUDY.md",
    "docs/DEPLOYMENT.md": "docs/DEPLOYMENT.md",
    "docs/GITHUB_UPLOAD_GUIDE.md": "docs/GITHUB_UPLOAD_GUIDE.md",
    "docs/KPI_AND_SEGMENTATION_RULES.md": "docs/KPI_AND_SEGMENTATION_RULES.md",
    "docs/POWER_QUERY_AND_REFRESH_GUIDE.md": "docs/POWER_QUERY_AND_REFRESH_GUIDE.md",
    "reports/INDEPENDENT_RECONCILIATION.md": "reports/INDEPENDENT_RECONCILIATION.md",
    "reports/EXECUTION_AND_QA_STATUS.md": "reports/EXECUTION_AND_QA_STATUS.md",
    "reports/PYTEST_RESULTS.txt": "reports/PYTEST_RESULTS.txt",
    "reports/M_SYNTAX_CHECK.txt": "reports/M_SYNTAX_CHECK.txt",
    "reports/BROWSER_SMOKE_CHECK.txt": "reports/BROWSER_SMOKE_CHECK.txt",
    "reports/independent_audit_baseline.csv": "reports/independent_audit_baseline.csv",
    "reports/independent_audit_full_input_baseline_asof.csv": "reports/independent_audit_full_input_baseline_asof.csv",
    "reports/independent_audit_refreshed.csv": "reports/independent_audit_refreshed.csv",
    "reports/BATCH_DELTA.md": "reports/BATCH_DELTA.md",
    "reports/batch_delta_by_segment.csv": "reports/batch_delta_by_segment.csv",
    "reports/batch_segment_transition_matrix.csv": "reports/batch_segment_transition_matrix.csv",
    "power_query/00_Parameters.pq": "power_query/00_Parameters.pq",
    "power_query/01_Transactions_Classified.pq": "power_query/01_Transactions_Classified.pq",
    "power_query/02_CustomerFeatures.pq": "power_query/02_CustomerFeatures.pq",
    "power_query/03_Exceptions.pq": "power_query/03_Exceptions.pq",
    "power_query/04_Reconciliation.pq": "power_query/04_Reconciliation.pq",
    "power_query/05_CurrencyIsolation.pq": "power_query/05_CurrencyIsolation.pq",
}


def main():
    parser = argparse.ArgumentParser(description="Package the presentation, workbooks, data, and setup guide for review.")
    parser.add_argument("--output", type=Path, default=ROOT.parent / "R01_client_handoff.zip")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    if args.output.exists() and not args.force:
        raise FileExistsError(f"Output already exists: {args.output}. Back it up and use --force to replace it.")
    missing = [name for name, source in FILES.items() if not (ROOT / source).is_file()]
    if missing:
        raise FileNotFoundError(f"Missing required handoff files: {', '.join(missing)}")
    if (ROOT / "docs/index.html").read_bytes() != (ROOT / "docs/browser_preview.html").read_bytes():
        raise ValueError("Website copies do not match. Rebuild and review the website before packaging.")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(args.output, "w", compression=ZIP_DEFLATED, compresslevel=9) as archive:
        for destination, source in FILES.items():
            archive.write(ROOT / source, destination)
    with ZipFile(args.output) as archive:
        if archive.testzip() is not None or set(archive.namelist()) != set(FILES):
            raise RuntimeError("The client archive failed its integrity check.")
    print(f"Packaged {len(FILES)} files: {args.output}")


if __name__ == "__main__":
    main()
