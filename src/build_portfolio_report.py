from __future__ import annotations

import argparse
import hashlib
import html
import json
import sys
from decimal import Decimal
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.rfm_engine import load_rules, run_rfm_pipeline


def display_money(value):
    return f"{Decimal(str(value)):,.2f}"


def display_number(value):
    return f"{int(value):,}"


def safe(value):
    return html.escape(str(value), quote=True)


def run_snapshot(filename, as_of):
    source = ROOT / "data" / "processed" / filename
    manifest = json.loads((ROOT / "data" / "data_manifest.json").read_text(encoding="utf-8"))
    actual_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    if actual_hash != manifest["processed_files"][filename]["sha256"]:
        raise ValueError(f"Input hash mismatch: {filename}. Review provenance before rendering.")
    transactions = pd.read_csv(source, dtype=str, keep_default_na=False)
    result = run_rfm_pipeline(transactions, as_of_date=as_of)
    if not result.reconciliation.status.eq("PASS").all():
        raise ValueError("Reconciliation must pass before the report is generated.")
    return result


def segment_bars(result):
    rows = result.segment_summary.sort_values("customer_count", ascending=False)
    maximum = int(rows.customer_count.max()) or 1
    output = []
    for row in rows.itertuples():
        width = max(0, min(100, int(row.customer_count) / maximum * 100))
        output.append(
            f'<div class="bar-row"><div class="bar-name">{safe(row.segment_name)}</div>'
            f'<div class="bar-track"><div class="bar-fill" style="width:{width:.2f}%"></div></div>'
            f'<div class="bar-value">{display_number(row.customer_count)}</div></div>'
        )
    return "\n".join(output)


def segment_table(result):
    total = len(result.customer_features)
    rows = []
    for row in result.segment_summary.itertuples():
        share = 100 * int(row.customer_count) / total if total else 0
        rows.append(
            f'<tr><td><span class="code">{safe(row.segment_code)}</span>'
            f'<strong>{safe(row.segment_name)}</strong></td>'
            f'<td class="number">{display_number(row.customer_count)}</td>'
            f'<td class="number">{share:.2f}%</td>'
            f'<td class="number">{display_money(row.net_monetary)}</td></tr>'
        )
    return "\n".join(rows)


def delta_table(baseline, refreshed):
    left = baseline.segment_summary.set_index("segment_code")
    right = refreshed.segment_summary.set_index("segment_code")
    rows = []
    for code in left.index:
        before = left.loc[code]
        after = right.loc[code]
        delta = int(after.customer_count) - int(before.customer_count)
        change = Decimal(str(after.net_monetary)) - Decimal(str(before.net_monetary))
        rows.append(
            f'<tr><td><strong>{safe(before.segment_name)}</strong></td>'
            f'<td class="number">{display_number(before.customer_count)}</td>'
            f'<td class="number">{display_number(after.customer_count)}</td>'
            f'<td class="number">{delta:+,}</td>'
            f'<td class="number">{change:+,.2f}</td></tr>'
        )
    return "\n".join(rows)


def validate_report_scope(baseline, refreshed):
    rules = load_rules()
    manifest = json.loads((ROOT / "data" / "data_manifest.json").read_text(encoding="utf-8"))
    recency = [entry["max_days"] for entry in rules["recency_score_rules_max_days_inclusive"]]
    frequency = [entry["min_orders"] for entry in rules["frequency_score_rules_min_orders_inclusive"]]
    monetary = [entry["min_net_amount"] for entry in rules["monetary_score_rules_min_net_gbp_inclusive"]]
    if recency != [14, 30, 90, 180, None] or frequency != [8, 4, 3, 2, 1] or monetary != [2000, 1000, 500, 250, None]:
        raise ValueError("Scoring rules changed. Update and verify the report narrative before rendering.")
    if (baseline.as_of_date, refreshed.as_of_date) != ("2011-11-30", "2011-12-09"):
        raise ValueError("Snapshot dates changed. Update and verify the report narrative before rendering.")
    if refreshed.input_row_count - baseline.input_row_count != 1015:
        raise ValueError("The batch size changed. Update and verify the report narrative before rendering.")
    if manifest.get("doi") != "10.24432/C5BW33" or manifest["raw_workbook"]["exact_duplicate_line_rows_removed"] != 5268:
        raise ValueError("Source or transformation changed. Update and verify the attribution and narrative.")


def render_report(baseline, refreshed):
    validate_report_scope(baseline, refreshed)
    base_net = sum(Decimal(str(x)) for x in baseline.customer_features.net_monetary)
    full_net = sum(Decimal(str(x)) for x in refreshed.customer_features.net_monetary)
    champions = baseline.segment_summary.set_index("segment_code").loc["SEG-01"]
    lapsed = baseline.segment_summary.set_index("segment_code").loc["SEG-06"]
    examples = refreshed.customer_features.set_index("customer_key")
    c1 = examples.loc["CUST-12346"]
    c2 = examples.loc["CUST-16446"]
    values = {
        "__BASE_CUSTOMERS__": display_number(len(baseline.customer_features)),
        "__BASE_NET__": display_money(base_net),
        "__BASE_INPUT__": display_number(baseline.input_row_count),
        "__BASE_ELIGIBLE__": display_number(len(baseline.eligible_transactions)),
        "__BASE_EXCEPTIONS__": display_number(len(baseline.exceptions)),
        "__FULL_CUSTOMERS__": display_number(len(refreshed.customer_features)),
        "__FULL_NET__": display_money(full_net),
        "__FULL_EXCEPTIONS__": display_number(len(refreshed.exceptions)),
        "__NET_CHANGE__": display_money(full_net - base_net),
        "__CUSTOMER_CHANGE__": f"{len(refreshed.customer_features)-len(baseline.customer_features):+,}",
        "__CHAMPIONS__": display_number(champions.customer_count),
        "__CHAMPIONS_NET__": display_money(champions.net_monetary),
        "__LAPSED__": display_number(lapsed.customer_count),
        "__BAR_ROWS__": segment_bars(baseline),
        "__SEGMENT_ROWS__": segment_table(baseline),
        "__DELTA_ROWS__": delta_table(baseline, refreshed),
        "__EXAMPLE_ONE_GROSS__": display_money(c1.gross_monetary),
        "__EXAMPLE_ONE_RETURNS__": display_money(c1.return_monetary),
        "__EXAMPLE_ONE_NET__": display_money(c1.net_monetary),
        "__EXAMPLE_TWO_GROSS__": display_money(c2.gross_monetary),
        "__EXAMPLE_TWO_RETURNS__": display_money(c2.return_monetary),
        "__EXAMPLE_TWO_NET__": display_money(c2.net_monetary),
    }
    document = '''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="author" content="fotroslab">
<title>Auditable RFM Ledger | Portfolio Case Study</title>
<style>
@page{size:A4;margin:0}*{box-sizing:border-box}html,body{margin:0;padding:0}body{font-family:Arial,Helvetica,sans-serif;font-variant-ligatures:none;font-feature-settings:"liga" 0;color:#233345;background:#eaf0f4;-webkit-print-color-adjust:exact;print-color-adjust:exact}
.page{position:relative;width:210mm;height:297mm;margin:0 auto 12px;padding:15mm 16mm 16mm;background:#fff;overflow:hidden;break-after:page;page-break-after:always}.page:last-child{break-after:auto;page-break-after:auto}.top{display:flex;justify-content:space-between;align-items:center;padding-bottom:5mm;border-bottom:1px solid #dce5ec;font-size:10.5px;font-weight:700;letter-spacing:.13em;color:#16324f}.top .right{color:#52687a;font-weight:600}.accent{color:#ad4320}.eyebrow{margin:9mm 0 3mm;color:#ad4320;font-size:10.5px;font-weight:800;letter-spacing:.15em;text-transform:uppercase}.hero{margin:0;color:#16324f;font-size:35px;letter-spacing:-.045em;line-height:1.06;font-weight:800}.intro{margin:4mm 0 0;max-width:620px;font-size:12px;line-height:1.55;color:#526779}.cards{display:grid;grid-template-columns:repeat(4,1fr);gap:3mm;margin-top:7mm}.metric{min-height:24mm;padding:3.6mm;background:#f3f7fa;border:1px solid #e3ebf0;border-radius:5px}.metric-label{font-size:9.5px;letter-spacing:.09em;text-transform:uppercase;color:#52687a;font-weight:700}.metric-value{margin-top:2.6mm;font-weight:800;color:#16324f;font-size:19px;letter-spacing:-.025em;white-space:nowrap}.metric-note{font-size:9.5px;color:#52687a;margin-top:1.8mm}.section-top{display:flex;justify-content:space-between;align-items:end;gap:5mm;margin-top:9mm;margin-bottom:3mm}.kicker{font-size:9.5px;letter-spacing:.15em;color:#ad4320;text-transform:uppercase;font-weight:800}.section-top h2,.page-title{margin:1.5mm 0 0;font-size:23px;line-height:1.15;letter-spacing:-.025em;color:#16324f}.section-top p{font-size:10.5px;color:#52687a;text-align:right;max-width:66mm;line-height:1.4;margin:0}.bars{border-top:1px solid #e1e9ef;padding-top:3mm}.bar-row{height:8.4mm;display:grid;grid-template-columns:51mm 1fr 15mm;align-items:center;gap:3mm;font-size:11px}.bar-name{font-weight:600;color:#34495c}.bar-track{height:3.8mm;background:#eef3f6;border-radius:2mm;overflow:hidden}.bar-fill{height:100%;background:#c85a32;border-radius:2mm}.bar-value{text-align:right;font-weight:700;color:#16324f;font-variant-numeric:tabular-nums}.callout{margin-top:6mm;border-left:3px solid #c85a32;padding:2.5mm 4mm;background:#fbf7f4;color:#3b4e60;font-size:11px;line-height:1.5}.callout strong{color:#16324f}.mini-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:4mm;margin-top:7mm}.mini{border-top:2px solid #dae5ec;padding-top:3mm}.mini h3{font-size:11px;color:#16324f;margin:0 0 2mm}.mini p{font-size:10.5px;line-height:1.45;color:#52687a;margin:0}.footer{position:absolute;bottom:9mm;left:16mm;right:16mm;border-top:1px solid #e1e9ef;padding-top:3mm;display:flex;justify-content:space-between;gap:4mm;font-size:9.5px;color:#52687a;line-height:1.4}.footer .credit{max-width:150mm}.footer .page-no{white-space:nowrap;font-weight:700;color:#16324f}.heading-block{margin-top:9mm}.heading-block .eyebrow{margin:0 0 2mm}.page-title{font-size:29px}.lead{color:#596f81;font-size:12px;line-height:1.5;margin:3mm 0 0;max-width:165mm}.ledger{width:100%;border-collapse:collapse;margin-top:7mm;font-size:11px;table-layout:fixed}.ledger thead th{background:#16324f;color:white;font-size:9.5px;letter-spacing:.08em;text-transform:uppercase;text-align:left;padding:3.1mm 3mm}.ledger thead th.number{text-align:right}.ledger td{padding:2.6mm 3mm;border-bottom:1px solid #e5ecf1;vertical-align:middle;color:#34495c}.ledger tbody tr:nth-child(even){background:#f8fafb}.ledger .number{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}.ledger strong{display:block;font-size:11px;color:#16324f}.ledger .code{display:block;color:#52687a;font-size:9.5px;margin-bottom:1mm}.summary-line{display:flex;justify-content:space-between;align-items:center;margin-top:3mm;padding:3mm;background:#edf3f7;color:#16324f;font-size:11px;font-weight:700}.section-sub{margin-top:8mm}.section-sub h2{margin:1mm 0 0;color:#16324f;font-size:18px}.band-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:3mm;margin-top:4mm}.band{min-height:26mm;padding:3.5mm;background:#f5f8fa;border:1px solid #e3ebf0;border-radius:4px}.band b{display:block;color:#16324f;font-size:11px;margin-bottom:2mm}.band p{margin:0;color:#526779;font-size:10.5px;line-height:1.55}.fine{font-size:10.5px;color:#52687a;line-height:1.5;margin:4mm 0 0}.delta-cards{display:grid;grid-template-columns:repeat(3,1fr);gap:3mm;margin-top:6mm}.delta-card{padding:4mm;background:#f1f6f9;border:1px solid #e1eaf0;min-height:23mm;border-radius:4px}.delta-card b{display:block;color:#16324f;font-size:20px;letter-spacing:-.02em}.delta-card span{display:block;color:#52687a;font-size:10.5px;margin-top:2mm;line-height:1.4}.delta-table{margin-top:5mm}.delta-table td{padding:2.1mm 2.5mm;font-size:10.5px}.delta-table thead th{padding:2.7mm 2.5mm}.delta-table strong{font-size:10.5px}.evidence{display:grid;grid-template-columns:repeat(2,1fr);gap:4mm;margin-top:6mm}.evidence-card{border:1px solid #dce6ed;padding:3.5mm;border-radius:4px}.evidence-card h3{margin:0 0 1.5mm;color:#16324f;font-size:11px}.evidence-card p{margin:0;color:#52687a;font-size:10.5px;line-height:1.45}.method-note{margin-top:5mm;padding:3.5mm 4mm;background:#f3f7fa;border-left:3px solid #2b6cb0;color:#4b6273;font-size:10.5px;line-height:1.45}.method-note strong{color:#16324f}a{color:#285d88;text-decoration:none}@media screen{.page:first-child{margin-top:12px}}@media print{body{background:#fff}.page{margin:0}}
</style></head><body>
<section class="page" aria-label="Portfolio overview">
<div class="top"><span>FOTROSLAB <span class="accent">/</span> CUSTOMER ANALYTICS</span><span class="right">PORTFOLIO CASE STUDY</span></div>
<div class="eyebrow">Excel / Rule-based RFM / Historical retail data</div>
<h1 class="hero">Every segment has<br>a ledger behind it.</h1>
<p class="intro">A transparent customer-segmentation workbook that connects purchase behavior to a clear record of returns, exceptions, and reconciliation.</p>
<div class="cards"><div class="metric"><div class="metric-label">Customers</div><div class="metric-value">__BASE_CUSTOMERS__</div><div class="metric-note">Defined universe</div></div><div class="metric"><div class="metric-label">Net merchandise</div><div class="metric-value">__BASE_NET__</div><div class="metric-note">GBP / net of returns</div></div><div class="metric"><div class="metric-label">Input invoices</div><div class="metric-value">__BASE_INPUT__</div><div class="metric-note">One row per invoice</div></div><div class="metric"><div class="metric-label">Quarantined</div><div class="metric-value">__BASE_EXCEPTIONS__</div><div class="metric-note">Rows shown for review</div></div></div>
<div class="section-top"><div><div class="kicker">01 / Baseline snapshot</div><h2>Customers by segment</h2></div><p>As of 30 November 2011<br>Customer count; fixed RFM rules</p></div>
<div class="bars">__BAR_ROWS__</div>
<div class="callout"><strong>Review, do not assume.</strong> __LAPSED__ customers fall into the Hibernating / Lapsed rule. __CHAMPIONS__ Champions contribute GBP __CHAMPIONS_NET__ in observed net merchandise value. These are descriptive historical measures, not predictions or campaign results.</div>
<div class="mini-grid"><div class="mini"><h3>Clear definitions</h3><p>Fixed scoring bands and first-match segments give every customer a traceable label.</p></div><div class="mini"><h3>Returns included</h3><p>Eligible cancellations reduce customer monetary value rather than disappearing from the ledger.</p></div><div class="mini"><h3>Visible exceptions</h3><p>Missing identities, future dates and invalid or conflicting records are reported separately.</p></div></div>
<div class="footer"><div class="credit">Self-initiated portfolio concept / planned demo; not a client engagement.<br>Source: UCI Online Retail / Daqing Chen / CC BY 4.0 / DOI 10.24432/C5BW33</div><div class="page-no">01 / 03</div></div>
</section>
<section class="page" aria-label="Segment ledger">
<div class="top"><span>FOTROSLAB <span class="accent">/</span> CUSTOMER ANALYTICS</span><span class="right">BASELINE / 30 NOV 2011</span></div>
<div class="heading-block"><div class="eyebrow">02 / The segment ledger</div><h1 class="page-title">A clear view of the baseline.</h1><p class="lead">One customer occupies exactly one segment. Amounts are GBP net merchandise value, with returns retained as negative amounts.</p></div>
<table class="ledger"><colgroup><col style="width:48%"><col style="width:16%"><col style="width:16%"><col style="width:20%"></colgroup><thead><tr><th>Segment</th><th class="number">Customers</th><th class="number">Share</th><th class="number">Net GBP</th></tr></thead><tbody>__SEGMENT_ROWS__</tbody></table>
<div class="summary-line"><span>All segments / __BASE_CUSTOMERS__ customers</span><span>GBP __BASE_NET__</span></div>
<div class="section-sub"><div class="kicker">Scoring framework</div><h2>Fixed rules, consistent ties.</h2></div>
<div class="band-grid"><div class="band"><b>Recency / days</b><p>0-14: 5 &nbsp; | &nbsp; 15-30: 4<br>31-90: 3 &nbsp; | &nbsp; 91-180: 2<br>181+: 1</p></div><div class="band"><b>Frequency / purchases</b><p>8+: 5 &nbsp; | &nbsp; 4-7: 4<br>3: 3 &nbsp; | &nbsp; 2: 2<br>1: 1</p></div><div class="band"><b>Monetary / GBP net</b><p>2,000+: 5 &nbsp; | &nbsp; 1,000+: 4<br>500+: 3 &nbsp; | &nbsp; 250+: 2<br>Below 250: 1</p></div></div>
<p class="fine">No valid purchase is classified separately as SEG-08; customers with at least one purchase and non-positive net are SEG-07. Thresholds are illustrative business rules, not validated customer truth. See the complete rule and exception definitions in the project documentation.</p>
<div class="footer"><div class="credit">Snapshot: __BASE_INPUT__ input invoices / __BASE_ELIGIBLE__ eligible transactions / __BASE_EXCEPTIONS__ exceptions.<br>Source: UCI Online Retail / Daqing Chen / CC BY 4.0</div><div class="page-no">02 / 03</div></div>
</section>
<section class="page" aria-label="Comparison and verification">
<div class="top"><span>FOTROSLAB <span class="accent">/</span> CUSTOMER ANALYTICS</span><span class="right">BASELINE TO DECEMBER</span></div>
<div class="heading-block"><div class="eyebrow">03 / Comparison and controls</div><h1 class="page-title">A second snapshot, with context.</h1><p class="lead">The later snapshot adds 1,015 historical invoices and moves the as-of date to 9 December 2011. Recency changes as time advances.</p></div>
<div class="delta-cards"><div class="delta-card"><b>__FULL_CUSTOMERS__</b><span>Customers after the batch<br>__CUSTOMER_CHANGE__ versus baseline</span></div><div class="delta-card"><b>__FULL_NET__</b><span>Net merchandise GBP<br>after the batch</span></div><div class="delta-card"><b>__NET_CHANGE__</b><span>GBP net difference<br>not a campaign outcome</span></div></div>
<table class="ledger delta-table"><colgroup><col style="width:38%"><col style="width:13%"><col style="width:13%"><col style="width:13%"><col style="width:23%"></colgroup><thead><tr><th>Segment</th><th class="number">Base</th><th class="number">Later</th><th class="number">Change</th><th class="number">Net change GBP</th></tr></thead><tbody>__DELTA_ROWS__</tbody></table>
<p class="fine">Changes reflect both additional transactions and a later as-of date. They are not evidence of causal uplift. The later snapshot reports __FULL_EXCEPTIONS__ exception rows.</p>
<div class="evidence"><div class="evidence-card"><h3>Return offset / CUST-12346</h3><p>Gross GBP __EXAMPLE_ONE_GROSS__ plus returns GBP __EXAMPLE_ONE_RETURNS__ gives net GBP __EXAMPLE_ONE_NET__. The record is classified as Return-Offset.</p></div><div class="evidence-card"><h3>Small net / CUST-16446</h3><p>Gross GBP __EXAMPLE_TWO_GROSS__ plus returns GBP __EXAMPLE_TWO_RETURNS__ gives net GBP __EXAMPLE_TWO_NET__. Gross-only analysis would overstate value.</p></div></div>
<div class="method-note"><strong>Scope and verification.</strong> Real UCI data was cleaned and aggregated to invoice grain; 5,268 identical line items were removed under a documented assumption. The workbooks contain saved snapshots. Power Query scripts are supplied separately; connections are not preinstalled and native Excel refresh remains unverified. Read the provenance, rules, and refresh guide before reuse.</div>
<div class="footer"><div class="credit">Source: Chen, D. (2015), Online Retail, UCI Machine Learning Repository.<br>DOI: <a href="https://doi.org/10.24432/C5BW33">10.24432/C5BW33</a> / <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a> / Adapted from the original dataset.</div><div class="page-no">03 / 03</div></div>
</section></body></html>'''
    for key, value in values.items():
        document = document.replace(key, value)
    if "__" in document:
        raise ValueError("A report placeholder was not populated.")
    return document


def main():
    parser = argparse.ArgumentParser(description="Build the printable report source from the real transaction snapshots.")
    parser.add_argument("--output", type=Path, default=ROOT / "docs" / "report_print.html")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    if args.output.exists() and not args.force:
        raise FileExistsError(f"Output already exists: {args.output}. Choose a new path or explicitly use --force.")
    baseline = run_snapshot("transactions_baseline_2011_11.csv", "2011-11-30")
    refreshed = run_snapshot("transactions_full_2010_2011.csv", "2011-12-09")
    content = render_report(baseline, refreshed)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(content, encoding="utf-8")
    print(f"Built report source: {args.output}")


if __name__ == "__main__":
    main()
