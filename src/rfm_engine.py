"""Rule-based, single-currency RFM with quarantines and penny-exact checks."""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

REQUIRED_COLUMNS = ("transaction_id", "customer_key", "purchase_date", "net_amount", "currency", "return_flag")
CUSTOMER_COLUMNS = ["customer_key", "as_of_date", "currency", "country", "first_valid_purchase_date", "last_valid_purchase_date", "recency_days", "valid_purchase_count", "return_txn_count", "gross_monetary", "return_monetary", "net_monetary", "r_score", "f_score", "m_score", "rfm_code", "segment_code", "segment_name", "action_priority"]
EXCEPTION_COLUMNS = ["input_row_num", "transaction_id", "customer_key", "purchase_date", "net_amount", "raw_net_amount", "currency", "return_flag", "exception_reason", "txn_type", "country"]


class SchemaValidationError(ValueError):
    """Input is missing mandatory fields or has ambiguous column names."""


def is_null(value: Any) -> bool:
    if value is None:
        return True
    try:
        result = pd.isna(value)
        return bool(result) if not hasattr(result, "__len__") else False
    except (TypeError, ValueError):
        return False


def text(value: Any) -> str:
    return "" if is_null(value) else str(value).strip()


def sanitize_excel_text(value: Any) -> str:
    """Prefix a quote to dangerous untrusted spreadsheet text, including after whitespace.

    Apply at every XLSX or CSV export boundary, never before duplicate/group logic.
    """
    if is_null(value):
        return ""
    value = str(value)
    if value.startswith(("'", "=", "+", "-", "@", "\t", "\r", "\n")) or value.lstrip().startswith(("=", "+", "-", "@", "\t", "\r", "\n")):
        return "'" + value
    return value


def load_rules(config_path: Path | None = None) -> dict[str, Any]:
    path = config_path or Path(__file__).resolve().parents[1] / "config" / "rfm_rules.json"
    return json.loads(path.read_text(encoding="utf-8"))


def _parse_date(value: Any) -> date | None:
    if is_null(value):
        return None
    if isinstance(value, (datetime, date, pd.Timestamp)):
        return value.date() if hasattr(value, "date") else value
    raw = text(value)
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
        return None
    try:
        return date.fromisoformat(raw)
    except ValueError:
        return None


def _parse_cents(value: Any) -> int | None:
    """Accept finite, cent-precision values; do not silently round fractional cents."""
    if is_null(value) or isinstance(value, (bool, np.bool_)):
        return None
    raw = text(value)
    if not raw or not re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)", raw):
        return None
    try:
        n = Decimal(raw)
        if not n.is_finite() or n * 100 != (n * 100).to_integral_value() or abs(n) > Decimal('90000000000'):
            return None
        return int(n * 100)
    except (InvalidOperation, ValueError, OverflowError):
        return None


def _parse_bool_flag(value: Any) -> bool | None:
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    val = text(value).lower()
    if val in {"true", "1", "yes", "y", "t"}:
        return True
    if val in {"false", "0", "no", "n", "f"}:
        return False
    return None


def score_recency(recency_days: int, rules: dict[str, Any]) -> int:
    if recency_days < 0:
        raise ValueError("Recency cannot be negative.")
    for band in rules["recency_score_rules_max_days_inclusive"]:
        if band["max_days"] is None or recency_days <= band["max_days"]:
            return int(band["score"])
    raise ValueError("No recency band matches.")


def score_frequency(valid_orders: int, rules: dict[str, Any]) -> int:
    if valid_orders <= 0:
        return 0
    for band in rules["frequency_score_rules_min_orders_inclusive"]:
        if valid_orders >= band["min_orders"]:
            return int(band["score"])
    raise ValueError("No frequency band matches.")


def score_monetary(net_monetary: float, rules: dict[str, Any]) -> int:
    for band in rules["monetary_score_rules_min_net_gbp_inclusive"]:
        if band["min_net_amount"] is None or Decimal(str(net_monetary)) >= Decimal(str(band["min_net_amount"])):
            return int(band["score"])
    raise ValueError("No monetary band matches.")


def assign_segment(valid_orders: int, net_monetary: float, r_score: int, f_score: int, m_score: int, rules: dict[str, Any]) -> tuple[str, str, str]:
    if valid_orders == 0:
        code = "SEG-08"
    elif net_monetary <= 0:
        code = "SEG-07"
    elif r_score >= 4 and f_score >= 4 and m_score >= 4:
        code = "SEG-01"
    elif r_score >= 3 and f_score >= 3 and m_score >= 3:
        code = "SEG-02"
    elif r_score >= 4:
        code = "SEG-03"
    elif r_score <= 2 and (f_score >= 4 or m_score >= 4):
        code = "SEG-04"
    elif r_score == 3:
        code = "SEG-05"
    else:
        code = "SEG-06"
    meta = next(s for s in rules["segment_definitions_ordered"] if s["segment_code"] == code)
    return code, meta["segment_name"], meta["action_priority"]


@dataclass
class RFMRunResult:
    as_of_date: str
    reporting_currency: str
    input_row_count: int
    eligible_transactions: pd.DataFrame
    exceptions: pd.DataFrame
    customer_features: pd.DataFrame
    segment_summary: pd.DataFrame
    reconciliation: pd.DataFrame
    currency_isolation_summary: pd.DataFrame


def validate_schema(df: pd.DataFrame) -> None:
    if not isinstance(df, pd.DataFrame):
        raise SchemaValidationError("Input transactions must be a pandas DataFrame.")
    if not df.columns.is_unique:
        raise SchemaValidationError("Duplicate input column names are not allowed.")
    missing = [col for col in REQUIRED_COLUMNS if col not in df.columns]
    if missing:
        raise SchemaValidationError(f"Missing required columns: {', '.join(missing)}")


def run_rfm_pipeline(transactions_df: pd.DataFrame, as_of_date: str | None = None, reporting_currency: str | None = None, rules: dict[str, Any] | None = None) -> RFMRunResult:
    validate_schema(transactions_df)
    rules = load_rules() if rules is None else rules
    as_of = _parse_date(rules["default_as_of_date"] if as_of_date is None else as_of_date)
    if as_of is None:
        raise ValueError("as_of_date must be a valid ISO date (YYYY-MM-DD).")
    currency = text(rules["default_reporting_currency"] if reporting_currency is None else reporting_currency).upper()
    if currency != "GBP":
        raise ValueError("Current monetary bands are GBP-only; do not use them for another currency.")



    rows = []
    extra_cols = [c for c in transactions_df.columns if c not in REQUIRED_COLUMNS]
    for i, source in enumerate(transactions_df.to_dict("records"), 1):
        r = {"input_row_num": i, "transaction_id": text(source["transaction_id"]),
             "customer_key": text(source["customer_key"]), "date": _parse_date(source["purchase_date"]),
             "raw_date": text(source["purchase_date"]), "cents": _parse_cents(source["net_amount"]),
             "raw_amount": text(source["net_amount"]), "currency": text(source["currency"]).upper(),
             "return_flag": _parse_bool_flag(source["return_flag"]), "raw_flag": text(source["return_flag"]),
             "txn_type": text(source.get("txn_type")).upper(), "country": text(source.get("country")) or "Unspecified"}


        r["signature"] = (r["customer_key"], r["date"].isoformat() if r["date"] else ("invalid", r["raw_date"]),
                          r["cents"] if r["cents"] is not None else ("invalid", r["raw_amount"]),
                          r["currency"], r["return_flag"] if r["return_flag"] is not None else ("invalid", r["raw_flag"]),
                          tuple((c, text(source[c])) for c in extra_cols))
        rows.append(r)


    abs_by_currency: dict[str, int] = {}
    for r in rows:
        if r["cents"] is not None:
            abs_by_currency[r["currency"]] = abs_by_currency.get(r["currency"], 0) + abs(r["cents"])
    if any(total > 900_000_000_000_000 for total in abs_by_currency.values()):
        raise ValueError("Per-currency absolute parsed total exceeds the supported pence precision limit.")
    signatures: dict[str, set] = {}
    for r in rows:
        if r["transaction_id"]:
            signatures.setdefault(r["transaction_id"], set()).add(r["signature"])
    conflicts = {tid for tid, sig in signatures.items() if len(sig) > 1}
    seen: set[str] = set()
    for r in rows:
        tid, cust, curr, dt, cents, flag, typ = (r[k] for k in ("transaction_id", "customer_key", "currency", "date", "cents", "return_flag", "txn_type"))
        if not tid:
            reason = "MISSING_TRANSACTION_ID"
        elif tid in conflicts:
            reason = "CONFLICTING_DUPLICATE_TXN"
        elif tid in seen:
            reason = "EXACT_DUPLICATE_TXN"
        elif not curr:
            reason = "MISSING_CURRENCY"
        elif curr != currency:
            reason = "CURRENCY_MISMATCH"
        elif dt is None:
            reason = "INVALID_OR_MISSING_DATE"
        elif dt > as_of:
            reason = "FUTURE_DATED_TXN"
        elif not cust:
            reason = "MISSING_CUSTOMER_KEY"
        elif cents is None:
            reason = "INVALID_OR_MISSING_NET_AMOUNT"
        elif flag is None:
            reason = "INVALID_RETURN_FLAG"
        elif typ in {"BAD_DEBT_ADJUSTMENT", "NON_MERCH_ONLY"} or cents == 0:
            reason = "ZERO_OR_NON_MERCH_AMOUNT"
        elif (flag and cents > 0) or (not flag and cents < 0):
            reason = "SIGN_FLAG_MISMATCH"
        else:
            reason = "VALID_RETURN" if flag else "VALID_PURCHASE"
        if tid:
            seen.add(tid)
        r["reason"] = reason
        r["eligible"] = reason in {"VALID_RETURN", "VALID_PURCHASE"}


        r["universe"] = r["eligible"] or (reason == "ZERO_OR_NON_MERCH_AMOUNT" and typ != "BAD_DEBT_ADJUSTMENT")

    eligible_rows = [r for r in rows if r["eligible"]]
    exception_rows = [r for r in rows if not r["eligible"]]
    eligible = pd.DataFrame([{"input_row_num": r["input_row_num"], "transaction_id": r["transaction_id"], "customer_key": r["customer_key"], "purchase_date": r["date"].isoformat(), "net_amount": r["cents"] / 100, "currency": r["currency"], "return_flag": r["return_flag"], "classification_code": r["reason"], "country": r["country"]} for r in eligible_rows], columns=["input_row_num", *REQUIRED_COLUMNS, "classification_code", "country"])
    exceptions = pd.DataFrame([{"input_row_num": r["input_row_num"], "transaction_id": r["transaction_id"], "customer_key": r["customer_key"], "purchase_date": r["raw_date"], "net_amount": r["cents"] / 100 if r["cents"] is not None else None, "raw_net_amount": r["raw_amount"], "currency": r["currency"], "return_flag": r["raw_flag"], "exception_reason": r["reason"], "txn_type": r["txn_type"], "country": r["country"]} for r in exception_rows], columns=EXCEPTION_COLUMNS)

    customers: dict[str, list[dict]] = {}
    for r in rows:
        if r["universe"]:
            customers.setdefault(r["customer_key"], []).append(r)
    features = []
    for key in sorted(customers):
        customer_rows = customers[key]
        purchases = [r for r in customer_rows if r["reason"] == "VALID_PURCHASE"]
        returns = [r for r in customer_rows if r["reason"] == "VALID_RETURN"]
        gross = sum(r["cents"] for r in purchases)
        ret = sum(r["cents"] for r in returns)
        net = gross + ret
        first = min((r["date"] for r in purchases), default=None)
        last = max((r["date"] for r in purchases), default=None)
        recency = (as_of - last).days if last else None
        rs = score_recency(recency, rules) if last else 0
        fs = score_frequency(len(purchases), rules) if last else 0
        ms = score_monetary(net / 100, rules) if last else 0
        code, name, priority = assign_segment(len(purchases), net / 100, rs, fs, ms, rules)
        features.append({"customer_key": key, "as_of_date": as_of.isoformat(), "currency": currency,
                         "country": customer_rows[0]["country"], "first_valid_purchase_date": first.isoformat() if first else "",
                         "last_valid_purchase_date": last.isoformat() if last else "", "recency_days": recency,
                         "valid_purchase_count": len(purchases), "return_txn_count": len(returns),
                         "gross_monetary": gross / 100, "return_monetary": ret / 100, "net_monetary": net / 100,
                         "r_score": rs, "f_score": fs, "m_score": ms, "rfm_code": f"{rs}{fs}{ms}",
                         "segment_code": code, "segment_name": name, "action_priority": priority})
    cf = pd.DataFrame(features, columns=CUSTOMER_COLUMNS)
    total_net = sum(_parse_cents(x) for x in cf["net_monetary"])
    summary = []
    for definition in rules["segment_definitions_ordered"]:
        subset = cf[cf["segment_code"] == definition["segment_code"]]
        count = len(subset)
        sums = {field: sum(_parse_cents(x) for x in subset[field]) for field in ("gross_monetary", "return_monetary", "net_monetary")}
        recencies = subset["recency_days"].dropna()
        summary.append({"segment_code": definition["segment_code"], "segment_name": definition["segment_name"], "action_priority": definition["action_priority"], "rule_summary": definition["rule_summary"],
                        "customer_count": count, "customer_share_pct": round(count / len(cf) * 100, 2) if len(cf) else 0.0,
                        "valid_purchase_count": int(subset["valid_purchase_count"].sum()), "return_txn_count": int(subset["return_txn_count"].sum()),
                        "avg_recency_days": round(float(recencies.mean()), 1) if len(recencies) else None,
                        "gross_monetary": sums["gross_monetary"] / 100, "return_monetary": sums["return_monetary"] / 100,
                        "net_monetary": sums["net_monetary"] / 100, "net_monetary_share_pct": round(sums["net_monetary"] / total_net * 100, 2) if total_net > 0 else 0.0,
                        "avg_net_per_customer": round(sums["net_monetary"] / 100 / count, 2) if count else 0.0})
    summary_df = pd.DataFrame(summary)

    cur_rows = []
    for curr in sorted({r["currency"] for r in rows}):
        sub = [r for r in rows if r["currency"] == curr]
        parsed = [r for r in sub if r["cents"] is not None]
        cur_rows.append({"currency": curr or "<MISSING>", "is_reporting_currency": curr == currency,
                         "total_rows": len(sub), "eligible_rows": sum(r["eligible"] for r in sub),
                         "exception_rows": sum(not r["eligible"] for r in sub), "unparseable_amount_rows": len(sub) - len(parsed),
                         "raw_parsed_net_sum": sum(r["cents"] for r in parsed) / 100,
                         "eligible_net_sum": sum(r["cents"] for r in parsed if r["eligible"]) / 100,
                         "quarantined_net_sum": sum(r["cents"] for r in parsed if not r["eligible"]) / 100})
    currencies = pd.DataFrame(cur_rows, columns=["currency", "is_reporting_currency", "total_rows", "eligible_rows", "exception_rows", "unparseable_amount_rows", "raw_parsed_net_sum", "eligible_net_sum", "quarantined_net_sum"])
    reporting = [r for r in rows if r["currency"] == currency and r["cents"] is not None]
    input_cents = sum(r["cents"] for r in reporting)
    exception_cents = sum(r["cents"] for r in reporting if not r["eligible"])
    eligible_cents = sum(r["cents"] for r in eligible_rows)
    summary_cents = sum(_parse_cents(x) for x in summary_df["net_monetary"])
    checks = [
        ("REC-01", "Input rows vs eligible plus quarantined", "rows", "Input rows", len(rows), "Eligible + exceptions", len(eligible_rows) + len(exception_rows)),
        ("REC-02", "Reporting-currency parsed net conservation", currency, "Input GBP parsed", input_cents, "Eligible + exceptions GBP parsed", eligible_cents + exception_cents),
        ("REC-03", "Eligible transactions vs customer net", currency, "Eligible GBP net", eligible_cents, "Customer GBP net", total_net),
        ("REC-04", "Customer net vs segment net", currency, "Customer GBP net", total_net, "Segment GBP net", summary_cents),
        ("REC-05", "Segmentation universe vs segment customers", "customers", "Distinct universe customers", len(customers), "Segment customer count", sum(s["customer_count"] for s in summary)),
        ("REC-06", "Non-reporting currency leakage", "rows", "Non-GBP eligible rows", sum(r["currency"] != currency for r in eligible_rows), "Target", 0),
        ("REC-07", "Future-date leakage", "rows", "Future eligible rows", sum(r["date"] > as_of for r in eligible_rows), "Target", 0),
    ]
    rec = []
    for cid, name, unit, ll, lhs, rl, rhs in checks:
        divisor = 100 if unit == currency else 1
        rec.append({"check_id": cid, "check_name": name, "unit": unit, "lhs_label": ll, "lhs_value": lhs / divisor, "rhs_label": rl, "rhs_value": rhs / divisor, "variance": (lhs - rhs) / divisor, "status": "PASS" if lhs == rhs else "FAIL"})
    return RFMRunResult(as_of.isoformat(), currency, len(rows), eligible, exceptions, cf, summary_df, pd.DataFrame(rec), currencies)
