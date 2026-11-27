from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.build_portfolio_report import display_money, display_number, run_snapshot, safe, validate_report_scope
from src.rfm_engine import load_rules


EXPECTED_RULES = {
    "SEG-01": "valid_orders >= 1 AND net_monetary > 0 AND R >= 4 AND F >= 4 AND M >= 4",
    "SEG-02": "valid_orders >= 1 AND net_monetary > 0 AND R >= 3 AND F >= 3 AND M >= 3 (not SEG-01)",
    "SEG-03": "valid_orders >= 1 AND net_monetary > 0 AND R >= 4 (not SEG-01/SEG-02)",
    "SEG-04": "valid_orders >= 1 AND net_monetary > 0 AND R <= 2 AND (F >= 4 OR M >= 4)",
    "SEG-05": "valid_orders >= 1 AND net_monetary > 0 AND R == 3 (not SEG-02)",
    "SEG-06": "valid_orders >= 1 AND net_monetary > 0 AND R <= 2 (not SEG-04)",
    "SEG-07": "valid_orders >= 1 AND net_monetary <= 0",
    "SEG-08": "valid_orders == 0 (only returns or non-scoring records in window)",
}


def validate_segment_rules():
    actual = {item["segment_code"]: item["rule_summary"] for item in load_rules()["segment_definitions_ordered"]}
    if actual != EXPECTED_RULES:
        raise ValueError("Segment definitions changed. Update and verify the walkthrough before rendering.")


def audit_score(name):
    path = ROOT / "reports" / name
    table = pd.read_csv(path)
    if len(table) != 11 or not table.status.eq("PASS").all():
        raise ValueError(f"The independent audit is incomplete or failing: {name}")
    return f"{int(table.status.eq('PASS').sum())}/{len(table)}"


def section(number, title, label, lead, content):
    return f'''<section class="page" aria-label="{safe(title)}">
<div class="top"><span>FOTROSLAB <span class="accent">/</span> CUSTOMER ANALYTICS</span><span class="right">COMPLETE PROJECT GUIDE</span></div>
<div class="heading-block"><div class="eyebrow">{number:02d} / {safe(label)}</div><h1 class="page-title">{safe(title)}</h1><p class="lead">{safe(lead)}</p></div>
{content}
<div class="footer"><div class="credit">Source: UCI Online Retail / Daqing Chen / CC BY 4.0 / DOI 10.24432/C5BW33<br>Independent portfolio concept; historical data and documented assumptions.</div><div class="page-no">{number:02d} / 08</div></div>
</section>'''


def build_document(base, full):
    validate_report_scope(base, full)
    validate_segment_rules()
    manifest = json.loads((ROOT / "data" / "data_manifest.json").read_text(encoding="utf-8"))
    workbook = manifest["raw_workbook"]
    reasons = base.exceptions.exception_reason.value_counts()
    expected_reasons = {"MISSING_CUSTOMER_KEY", "ZERO_OR_NON_MERCH_AMOUNT"}
    if set(reasons.index) != expected_reasons or int(reasons.sum()) != len(base.exceptions):
        raise ValueError("Baseline exception reasons changed. Update and verify the walkthrough before rendering.")
    base_map = base.customer_features.set_index("customer_key").segment_code
    full_map = full.customer_features.set_index("customer_key").segment_code
    common = base_map.index.intersection(full_map.index)
    changed = int(base_map.loc[common].ne(full_map.loc[common]).sum())
    new_customers = len(set(full_map.index) - set(base_map.index))
    base_audit = audit_score("independent_audit_baseline.csv")
    old_audit = audit_score("independent_audit_full_input_baseline_asof.csv")
    full_audit = audit_score("independent_audit_refreshed.csv")
    full_customers = full.customer_features.set_index("customer_key")
    first = full_customers.loc["CUST-12346"]
    second = full_customers.loc["CUST-16446"]
    source = (ROOT / "docs/report_print.html").read_text(encoding="utf-8")
    if source.count('class="page"') != 3 or source.count("</style>") != 1 or source.count("</body></html>") != 1:
        raise ValueError("The report print source is not the expected three-page document.")
    for number in (1, 2, 3):
        old = f"{number:02d} / 03"
        if source.count(old) != 1:
            raise ValueError("The source report page numbering is not recognized.")
        source = source.replace(old, f"{number:02d} / 08")
    source = source.replace("Auditable RFM Ledger | Portfolio Case Study", "Auditable RFM Ledger | Complete Project Guide")
    source = source.replace("Excel / Rule-based RFM / Historical retail data", "Complete project guide / Historical retail data", 1)
    extra_style = '''
.w-section{margin-top:6mm}.w-section h2{margin:1mm 0 0;color:#16324f;font-size:18px;line-height:1.2}.w-kicker{font-size:9.5px;letter-spacing:.14em;color:#ad4320;text-transform:uppercase;font-weight:800}.w-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:3mm;margin-top:4mm}.w-grid.three{grid-template-columns:repeat(3,minmax(0,1fr))}.w-card{padding:3.5mm 4mm;background:#f4f8fa;border:1px solid #dfe9ef;border-radius:4px}.w-card h3{margin:0 0 1.5mm;color:#16324f;font-size:11px;line-height:1.3}.w-card p{margin:0;color:#52687a;font-size:10.5px;line-height:1.47}.w-card b{color:#16324f}.w-big{font-size:20px;line-height:1.05;color:#16324f;font-weight:800;letter-spacing:-.025em}.w-small{font-size:10px;line-height:1.4;color:#52687a;margin-top:1.5mm}.w-note{margin-top:4mm;background:#fbf7f4;border-left:3px solid #c85a32;padding:3mm 4mm;color:#40586a;font-size:10.5px;line-height:1.45}.w-note strong{color:#16324f}.w-info{background:#f3f7fa;border-left-color:#2b6cb0}.w-table{width:100%;border-collapse:collapse;table-layout:fixed;margin-top:4mm;font-size:10.5px}.w-table th{background:#16324f;color:white;text-transform:uppercase;letter-spacing:.07em;text-align:left;font-size:9px;padding:2.5mm 3mm}.w-table td{border-bottom:1px solid #e2eaf0;padding:2.4mm 3mm;vertical-align:top;color:#34495c;line-height:1.32;overflow-wrap:anywhere}.w-table tr:nth-child(even) td{background:#f7fafb}.w-table td strong{color:#16324f}.w-table .num{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}.w-steps{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:3mm;margin-top:4mm}.w-step{border-top:3px solid #c85a32;padding-top:2mm}.w-step b{display:block;color:#16324f;font-size:11px}.w-step p{margin:1.5mm 0 0;color:#52687a;font-size:10px;line-height:1.42}.w-list{margin:3mm 0 0;padding-left:5mm;color:#52687a;font-size:10.5px;line-height:1.48}.w-list li{margin:0 0 1.5mm}.w-list strong{color:#16324f}.w-compare{margin-top:4mm;border:1px solid #dfe9ef;border-radius:4px;padding:3mm 4mm}.w-compare h3{margin:0 0 1mm;color:#16324f;font-size:11px}.w-compare p{margin:0;color:#52687a;font-size:10.5px;line-height:1.46}.w-source{font-size:10px;line-height:1.45;color:#52687a;margin:3mm 0 0}.w-source a{color:#285d88;text-decoration:underline}.w-badge{display:inline-block;padding:1mm 2mm;background:#e9f1f5;border-radius:2px;color:#16324f;font-size:9px;font-weight:700}.w-spacer{height:2mm}
'''
    source = source.replace("</style>", extra_style + "</style>")
    page4 = f'''<div class="w-grid three">
<div class="w-card"><div class="w-big">{display_number(workbook['raw_line_rows'])}</div><div class="w-small">Original UCI line items</div></div>
<div class="w-card"><div class="w-big">{display_number(workbook['exact_duplicate_line_rows_removed'])}</div><div class="w-small">Identical lines removed by assumption</div></div>
<div class="w-card"><div class="w-big">{display_number(full.input_row_count)}</div><div class="w-small">Invoices in the complete file</div></div></div>
<div class="w-section"><div class="w-kicker">Data preparation</div><h2>Four steps from source to analysis</h2></div>
<div class="w-steps"><div class="w-step"><b>01 / Read</b><p>Use the published UCI line-item workbook and record source hashes and license.</p></div><div class="w-step"><b>02 / Clean</b><p>Remove identical lines under an explicit assumption; separate service and charge codes.</p></div><div class="w-step"><b>03 / Aggregate</b><p>Validate customer, date and country consistency, then group lines into invoices.</p></div><div class="w-step"><b>04 / Classify</b><p>Evaluate identity, dates, duplicates, currency, amounts and return flags before scoring.</p></div></div>
<div class="w-note w-info"><strong>Baseline row balance:</strong> {display_number(base.input_row_count)} input invoices = {display_number(len(base.eligible_transactions))} eligible purchase or return transactions + {display_number(len(base.exceptions))} quarantined rows. Exceptions remain visible for review rather than being silently discarded.</div>
<div class="w-section"><div class="w-kicker">Baseline / primary exception reasons</div><h2>Why rows were held out</h2></div>
<table class="w-table"><colgroup><col style="width:72%"><col style="width:28%"></colgroup><thead><tr><th>Primary reason</th><th class="num">Invoice rows</th></tr></thead><tbody><tr><td><strong>Missing customer key</strong></td><td class="num">{display_number(reasons['MISSING_CUSTOMER_KEY'])}</td></tr><tr><td><strong>Zero / non-merchandise / bad-debt adjustment</strong></td><td class="num">{display_number(reasons['ZERO_OR_NON_MERCH_AMOUNT'])}</td></tr></tbody></table>
<p class="w-source">The later snapshot adds {display_number(new_customers)} customers to the universe; {display_number(changed)} existing customers change segment. New invoices and the later as-of date can both contribute to those changes.</p>
<div class="w-note"><strong>Important assumptions:</strong> identical lines can be legitimate repeated items, so removal is not proof of an error. Four source lines with fractional-penny amounts were rounded at line level. GBP values exclude selected non-merchandise charges; they are not profit or statutory revenue.</div>'''
    page5 = f'''<div class="w-grid three"><div class="w-card"><h3>R / Recency</h3><p>Days since the last valid purchase. A smaller number means a more recent purchase.</p></div><div class="w-card"><h3>F / Frequency</h3><p>Count of valid positive purchase invoices. Returns do not increase this count.</p></div><div class="w-card"><h3>M / Monetary</h3><p>Eligible purchase value plus negative returns, in GBP. This can be zero or negative.</p></div></div>
<div class="w-section"><div class="w-kicker">First-match segment waterfall</div><h2>Each customer receives one label</h2></div>
<table class="w-table"><colgroup><col style="width:8%"><col style="width:37%"><col style="width:55%"></colgroup><thead><tr><th>#</th><th>Segment</th><th>Condition after earlier matches</th></tr></thead><tbody>
<tr><td>1</td><td><strong>SEG-08 / No Valid Purchase</strong></td><td>No valid positive purchase in the supplied window.</td></tr>
<tr><td>2</td><td><strong>SEG-07 / Return-Offset</strong></td><td>At least one purchase; net value is zero or less.</td></tr>
<tr><td>3</td><td><strong>SEG-01 / Champions</strong></td><td>R, F and M scores are each at least 4.</td></tr>
<tr><td>4</td><td><strong>SEG-02 / Loyal Accounts</strong></td><td>R, F and M scores are each at least 3.</td></tr>
<tr><td>5</td><td><strong>SEG-03 / Recent</strong></td><td>R score is at least 4.</td></tr>
<tr><td>6</td><td><strong>SEG-04 / At-Risk High Value</strong></td><td>R is at most 2 and either F or M is at least 4.</td></tr>
<tr><td>7</td><td><strong>SEG-05 / Cooling</strong></td><td>R score is 3.</td></tr>
<tr><td>8</td><td><strong>SEG-06 / Hibernating</strong></td><td>All remaining scored customers.</td></tr></tbody></table>
<div class="w-note w-info"><strong>Scoring:</strong> the five fixed R, F and M bands are on page 2. Equal values receive equal scores. After the two overrides, each remaining segment has a valid purchase and positive net. These thresholds are demonstration assumptions, not proven optimal business rules.</div>
<div class="w-grid"><div class="w-card"><h3>Return offset / CUST-12346</h3><p>GBP {display_money(first.gross_monetary)} purchases plus GBP {display_money(first.return_monetary)} returns = GBP {display_money(first.net_monetary)} net. Classified SEG-07.</p></div><div class="w-card"><h3>Small net / CUST-16446</h3><p>GBP {display_money(second.gross_monetary)} purchases plus GBP {display_money(second.return_monetary)} returns = GBP {display_money(second.net_monetary)} net, as of 9 December 2011.</p></div></div>'''
    page6 = '''<div class="w-note w-info"><strong>Starting state:</strong> both workbooks contain saved customer, exception and reconciliation snapshots. They have formulas and chart definitions, but no Power Query connection is preinstalled. The second file is a Python-built later snapshot, not evidence of an Excel refresh.</div>
<div class="w-section"><div class="w-kicker">Eight workbook sheets</div><h2>Where to look and why</h2></div>
<table class="w-table"><colgroup><col style="width:31%"><col style="width:69%"></colgroup><thead><tr><th>Sheet</th><th>Purpose</th></tr></thead><tbody>
<tr><td><strong>Guide</strong></td><td>Project instructions, opening state and scope.</td></tr>
<tr><td><strong>Inputs_Config</strong></td><td>As-of date, source path and currency; edits alone do not refresh saved data.</td></tr>
<tr><td><strong>Manual_Walkthrough</strong></td><td>Twelve real invoices with four hand-checkable customer examples.</td></tr>
<tr><td><strong>customer_features</strong></td><td>One row per customer in the defined universe, with RFM values and labels.</td></tr>
<tr><td><strong>segment_summary</strong></td><td>Eight segments, formula-linked totals and two native chart definitions.</td></tr>
<tr><td><strong>exceptions</strong></td><td>Quarantined invoice rows with a primary reason and evidence.</td></tr>
<tr><td><strong>reconciliation</strong></td><td>Row, amount, customer and segment conservation checks.</td></tr>
<tr><td><strong>currency_audit</strong></td><td>Separate currency totals and counts of unparseable amounts.</td></tr></tbody></table>
<div class="w-section"><div class="w-kicker">A practical review</div><h2>From saved snapshot to desktop setup</h2></div>
<div class="w-steps"><div class="w-step"><b>01 / Open</b><p>Open a copy of workbook/excel_rfm.xlsx in compatible desktop Excel.</p></div><div class="w-step"><b>02 / Review</b><p>Read Guide, then inspect the summary, customer rows, exceptions and checks.</p></div><div class="w-step"><b>03 / Compare</b><p>Open the separately built later snapshot; compare the as-of dates and totals.</p></div><div class="w-step"><b>04 / Set up</b><p>For refresh, follow the six-query installation guide and validate on the target machine.</p></div></div>
<div class="w-note"><strong>Capacity:</strong> summary formulas cover at most 20,000 customer rows and include an overflow check. Native Excel rendering, query installation and Refresh All have not been verified in the build environment.</div>'''
    page7 = f'''<div class="w-section"><div class="w-kicker">Independent accounting checks</div><h2>Three real-data scenarios</h2></div>
<table class="w-table"><colgroup><col style="width:58%"><col style="width:21%"><col style="width:21%"></colgroup><thead><tr><th>Scenario</th><th class="num">Checks</th><th class="num">Result</th></tr></thead><tbody>
<tr><td><strong>Baseline / as of 30 November 2011</strong></td><td class="num">{base_audit}</td><td class="num">PASS</td></tr>
<tr><td><strong>Full file / old as-of date</strong></td><td class="num">{old_audit}</td><td class="num">PASS</td></tr>
<tr><td><strong>Full file / as of 9 December 2011</strong></td><td class="num">{full_audit}</td><td class="num">PASS</td></tr></tbody></table>
<div class="w-note w-info">With the full file and the old as-of date, 1,015 future invoices are quarantined and the customer features match the baseline. The separate audit checks row counts, parsed GBP amounts, gross purchases, returns and customer-to-segment totals.</div>
<div class="w-section"><div class="w-kicker">What was actually tested</div><h2>Evidence, with clear boundaries</h2></div>
<div class="w-grid"><div class="w-card"><h3>Python acceptance suite</h3><p>Boundary, ties, returns, duplicates, currency, precision, spreadsheet safety and real-data integration. See reports/PYTEST_RESULTS.txt for the recorded count.</p></div><div class="w-card"><h3>Six query scripts</h3><p>Power Query M grammar was statically parsed. Grammar success does not establish execution, semantics or parity with Python.</p></div><div class="w-card"><h3>Workbook structure</h3><p>Formulas, cached values and chart references were read from the file. This is not native Excel recalculation or chart rendering.</p></div><div class="w-card"><h3>Website presentation</h3><p>Limited offline Chromium desktop/mobile layout, chart and snapshot-button checks passed. This is not a full accessibility or cross-browser audit.</p></div></div>
<div class="w-note"><strong>Still unverified:</strong> Power Query installation, Refresh All, native Excel calculation and rendering, desktop parity, physical printing and public hosting. No PivotTable is included. A compatible Excel desktop is required for the outstanding refresh validation.</div>
<p class="w-source">A passing reconciliation proves conservation under these rules, not source completeness, commercial validity or a successful campaign.</p>'''
    page8 = f'''<div class="w-section"><div class="w-kicker">Positioning</div><h2>Distinct by design, not universally better</h2></div>
<div class="w-compare"><h3>Returns and auditability</h3><p>R01 nets eligible returns by customer, retains separate exception evidence and independently reconciles totals. The <a href="https://github.com/edaletsadigov/RFM-analysis">edaletsadigov RFM analysis</a> describes excluding C-prefix cancellations for its analysis. These are different policies, not proof that one is always correct.</p></div>
<div class="w-compare"><h3>Breadth versus a focused ledger</h3><p>The <a href="https://github.com/Gayathri-cell2005/rfm-customer-segmentation-excel">Gayathri Excel RFM project</a> documents cohort analysis, Power Pivot/DAX and slicers. R01 does not include those features; its emphasis is an explainable ledger, reconciliation and a portable presentation. Referenced projects were reviewed from public descriptions, not independently executed.</p></div>
<div class="w-grid"><div class="w-card"><h3>Strengths</h3><p>Real, attributed data; readable fixed rules; return handling; visible exceptions; independent checks; PDF, website and workbook for review.</p></div><div class="w-card"><h3>Trade-offs</h3><p>Historical data; illustrative rules; no prediction, PivotTable, automated outreach or verified native Excel refresh.</p></div></div>
<div class="w-section"><div class="w-kicker">Employer review order</div><h2>What to open</h2></div>
<table class="w-table"><colgroup><col style="width:49%"><col style="width:51%"></colgroup><thead><tr><th>File in the client handoff</th><th>What it shows</th></tr></thead><tbody>
<tr><td><strong>RFM_Project_Walkthrough.pdf</strong></td><td>The complete project story, method and test boundaries.</td></tr>
<tr><td><strong>RFM_Portfolio_Report.pdf</strong></td><td>A concise three-page results overview.</td></tr>
<tr><td><strong>Website/index.html</strong></td><td>Offline visual comparison of two saved snapshots.</td></tr>
<tr><td><strong>workbook/excel_rfm.xlsx</strong></td><td>Baseline workbook, ledger, charts and checks.</td></tr>
<tr><td><strong>docs/POWER_QUERY_AND_REFRESH_GUIDE.md</strong></td><td>Manual setup and target-machine validation steps.</td></tr></tbody></table>
<p class="w-source"><strong>Source and license:</strong> Chen, D. (2015), UCI Online Retail, <a href="https://doi.org/10.24432/C5BW33">DOI 10.24432/C5BW33</a>, <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. The data was adapted: identical-line removal under an assumption, merchandise filtering and invoice-level aggregation. No source endorsement is implied.</p>'''
    additional = "\n".join([
        section(4, "From source rows to an invoice ledger.", "Data and preparation", "The underlying observations are real historical UCI Online Retail records, not a live sales feed.", page4),
        section(5, "How each customer is classified.", "RFM logic", "The engine calculates customer-level features and applies a deterministic first-match rule order.", page5),
        section(6, "Inside the Excel workbook.", "Workbook walkthrough", "The workbook is a macro-free review artifact. Its snapshots are populated before any native query setup.", page6),
        section(7, "What the checks do and do not prove.", "Verification", "The evidence separates arithmetic reconciliation and structural checks from unverified native execution.", page7),
        section(8, "Why this project is useful.", "Differentiation and handoff", "This independent portfolio concept supports analysis and review; it does not claim a client engagement or measured impact.", page8),
    ])
    document = source.replace("</body></html>", additional + "</body></html>")
    if re.search(r"@@[A-Z_]+@@", document):
        raise ValueError("A walkthrough placeholder was not populated.")
    return document


def main():
    parser = argparse.ArgumentParser(description="Build the complete printable project guide from the real snapshots.")
    parser.add_argument("--output", type=Path, default=ROOT / "docs/RFM_Project_Walkthrough_Print.html")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    if args.output.exists() and not args.force:
        raise FileExistsError(f"Output already exists: {args.output}. Back it up and use --force to replace it.")
    base = run_snapshot("transactions_baseline_2011_11.csv", "2011-11-30")
    full = run_snapshot("transactions_full_2010_2011.csv", "2011-12-09")
    document = build_document(base, full)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(document, encoding="utf-8")
    print(f"Built complete project guide source: {args.output}")


if __name__ == "__main__":
    main()
