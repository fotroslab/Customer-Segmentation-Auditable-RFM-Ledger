# Customer Segmentation | Auditable RFM Ledger

**Self-initiated portfolio concept / planned demo; not a client engagement.**  
Maker: [fotroslab](https://github.com/fotroslab)

A rule-based Excel customer-segmentation case study using real historical UCI Online Retail data. The focus is not just attractive segments: the ledger makes returns, zero and missing values, duplicate conflicts, future dates and currency boundaries visible and reconcilable.

![Baseline customer counts by segment](assets/segment_customers_baseline.png)

## How it works

1. Start with the attributed UCI Online Retail line-item dataset. Apply the documented duplicate assumption, calculate merchandise values separately from selected service charges, and aggregate lines to one row per invoice.
2. Classify each invoice as an eligible purchase, eligible return, or a visible exception. Future dates, missing identities, conflicting IDs and other invalid records are not silently included.
3. For each customer in the defined universe, calculate **recency** (days since the last valid purchase), **frequency** (number of valid purchases), and **monetary** value (eligible purchases plus negative returns). Fixed bands and an ordered rule set assign exactly one segment.
4. Present the results in a macro-free workbook, an offline website, a short report and a complete project guide. Independent row and amount checks provide evidence of conservation under the stated rules. These are historical descriptive results, not profit, a live feed or proven campaign impact.

## Start here

- [Complete project guide (PDF)](docs/RFM_Project_Walkthrough.pdf): eight pages covering the data, method, results, workbook, verification and comparisons.
- [Portfolio report (PDF)](docs/RFM_Portfolio_Report.pdf): three print-ready pages with the segment ledger, comparison, source, and limitations.
- [Report cover (PNG)](assets/portfolio_report_page1.png): a browser-rendered image of the PDF report's first page, not an Excel screenshot.
- [Offline website](docs/index.html): switch between two already-generated historical snapshots. This is not a live dashboard or a screenshot of Excel. [Actual Chromium website capture](assets/browser_preview_desktop.png).
- [Excel workbook: baseline snapshot](workbook/excel_rfm.xlsx): open `segment_summary`, then `Guide`, `customer_features`, `exceptions`, `reconciliation` and `Manual_Walkthrough`.
- [Excel workbook: refreshed-data snapshot](workbook/excel_rfm_refreshed_snapshot.xlsx): a second independently built Python snapshot as of 2011-12-09, not proof of an Excel refresh.
- [Viewing, sharing and optional publication](docs/DEPLOYMENT.md) and [GitHub upload guide](docs/GITHUB_UPLOAD_GUIDE.md): what to send and step-by-step publication instructions.
- [Case study](docs/CASE_STUDY.md), [independent reconciliation](reports/INDEPENDENT_RECONCILIATION.md), [rules](docs/KPI_AND_SEGMENTATION_RULES.md), and [source attribution](data/DATA_PROVENANCE_AND_LICENSE.md).

**Refresh qualification:** the workbook is saved with static customer/exception/reconciliation snapshots. It contains live Excel formulas and charts linked to summary cells, but **Power Query connections are not preinstalled**. To enable file-path-based refresh, manually install the six supplied queries using [POWER_QUERY_AND_REFRESH_GUIDE.md](docs/POWER_QUERY_AND_REFRESH_GUIDE.md). Native Excel Desktop refresh, chart rendering and Pivot execution are **Unverified**; this Linux environment cannot run Excel. No PivotTable is included. The target desktop user's validation is an outstanding handoff step, not a completed capability claim.

## Public data and scope

[UCI Online Retail](https://archive.ics.uci.edu/dataset/352/online+retail), by Daqing Chen, London South Bank University, DOI [10.24432/C5BW33](https://doi.org/10.24432/C5BW33), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). This project adapts the real dataset: 541,909 source line rows become 536,641 rows after an explicitly assumed exact-line de-duplication, then 25,900 invoice-grain transactions. Excluded service/charge stock codes and all transformations are disclosed in the provenance file. The duplicate policy can remove legitimate repeated identical lines and must be reviewed for a production use case.

The CC BY 4.0 attribution above applies to the source dataset. No separate license for the project code is specified in this package; the owner should select one before any publication or reuse.

The input grain is **one invoice** with `transaction_id`, `customer_key`, `purchase_date`, `net_amount`, `currency`, and `return_flag`; the output grain is **one identified customer in the defined universe**, as of a selected date. Amounts and thresholds are **GBP only**. Returns reduce monetary value and do not count as purchases. No currency conversion, predicted churn, causal result, campaign uplift, ROI or lifetime value is claimed. The observation window is the supplied dataset, not a rolling interval. See [rules](docs/KPI_AND_SEGMENTATION_RULES.md) before interpreting results.

## Snapshot results

| Measure | Baseline, 2011-11-30 | Full data, 2011-12-09 |
|---|---:|---:|
| Input invoice rows | 24,885 | 25,900 |
| Eligible transactions | 20,873 | 21,785 |
| Quarantined transactions | 4,012 | 4,115 |
| Customers in segmentation universe | 4,331 | 4,372 |
| Eligible merchandise net, GBP | 7,927,324.91 | 8,265,476.93 |

The full-data run has GBP 338,152.02 higher customer net than the baseline. Both the extra transactions **and** the later as-of date can change segment assignments; this is not evidence of revenue uplift from any intervention. Feeding the full file with the old as-of date instead quarantines the 1,015 future invoices and reproduces the baseline customer features.

The 12 real invoices in `Manual_Walkthrough` illustrate return-only, offset, small-net and repeat-purchase cases. For example, at 2011-12-09, `CUST-12346` has GBP 77,183.60 of purchases and GBP -77,183.60 of returns, net zero and `SEG-07`. `CUST-16446` has gross GBP 168,472.50 and returns GBP -168,469.60, net GBP 2.90; gross-only analysis would materially overstate value. This is descriptive analysis of a public historical dataset, not a commercial result.

## What is delivered

| Path | Purpose |
|---|---|
| `workbook/excel_rfm.xlsx` | Cached baseline, transparent formulas, linked charts, exceptions and reconciliation. |
| `workbook/excel_rfm_refreshed_snapshot.xlsx` | Separately generated Python snapshot of the combined data, not an Excel refresh. |
| `power_query/*.pq` | Six ready-to-paste queries; manual installation and native validation required. |
| `config/rfm_rules.json` | Fixed thresholds and segment definitions for the Python implementation. |
| `data/processed/*.csv` | Baseline, batch and full real invoice-grain data. |
| `data/data_manifest.json` | Source checksums, processed hashes, counts and control sums. |
| `src/prepare_uci_data.py` | Download the official workbook and reproduce the invoice-level CSVs. |
| `src/rfm_engine.py` | Deterministic rule, quarantine, currency-isolation and integer-pence engine. |
| `src/build_workbook.py` | Build the baseline workbook, formula caches and native chart references. |
| `src/generate_reports_and_visuals.py` | Independent audit, real-data deltas, PNGs and self-contained website. |
| `src/build_portfolio_report.py`, `src/render_report.cjs` | Rebuild the concise report source, PDF and report-page PNG. |
| `src/build_project_walkthrough.py`, `src/render_walkthrough.cjs` | Build the complete eight-page project guide and its cover image. |
| `src/package_client_handoff.py` | Assemble the presentation-focused client handoff ZIP. |
| `docs/RFM_Project_Walkthrough.pdf`, `docs/RFM_Portfolio_Report.pdf`, `docs/index.html` | Complete guide, concise report, and offline website. |
| `assets/project_walkthrough_cover.png`, `assets/portfolio_report_page1.png` | Browser-rendered report cover images, not Excel screenshots. |
| `docs/DEPLOYMENT.md`, `docs/GITHUB_UPLOAD_GUIDE.md` | Viewing, sharing and optional repository/site-publishing instructions. |
| `src/check_m_syntax.cjs` | Optional static M grammar check using the pinned Node development dependency. |
| `tests/browser_smoke.cjs` | Optional offline Chromium desktop/mobile and snapshot-control smoke test. |
| `tests/test_rfm_acceptance.py` | Edge cases, thresholds, accounting, real batch, formula safety and workbook/preview structural checks. |
| `reports/EXECUTION_AND_QA_STATUS.md` | Exact completed/tested/unverified/blocked status. |
| `reports/ARTIFACT_SHA256.txt` | Project-file hashes at handoff; excludes itself and transient/raw caches. |

The query scripts mirror the Python rules but are a separate implementation; if thresholds change, synchronize the config, M query and manual Excel formulas and validate all three. The workbook's summary has a 20,000-customer limit with a visible overflow check. Reconciliation of money uses parseable values only; inspect `currency_audit` for unparseable amounts and exceptions even when checks pass.

## Rebuild and test

From the project root, use Python 3.10+. Create and activate a virtual environment using the instructions for your operating system, then install the dependencies:

```bash
python -m venv .venv
python -m pip install -r requirements.txt
```

The supplied processed data is ready to use. Re-downloading it is optional and requires network access. **Back up existing outputs before replacing them.** The data preparation, workbook, visual, and report builders require explicit `--force` to replace their saved outputs. Raw downloads are retained under `data/raw`, not deleted automatically. If a rebuild is required:

```bash
python src/prepare_uci_data.py --force
python src/build_workbook.py --force
python src/generate_reports_and_visuals.py --force
python src/build_portfolio_report.py --force
python src/build_project_walkthrough.py --force
```

The report generators verify input hashes and their documented source, batch size, dates and scoring bands. The full guide also checks the segment-rule descriptions and audit results. If those assumptions change, review the presentation narrative before rebuilding. PDF and report-cover rendering also requires Node.js 22+, the pinned Playwright package and Chromium. After installing the optional Node dependencies shown below, run `node src/render_report.cjs --force` and `node src/render_walkthrough.cjs --force`. Each rendering step overwrites its saved PDF and cover PNG only when `--force` is supplied; keep backups first. After rendering, run `pytest -q`, review all outputs, update the recorded QA status, run `python src/write_artifact_hashes.py`, and rebuild the client ZIP with `python src/package_client_handoff.py --force`.

To build a separate full-data snapshot with Python, choose a new output filename:

```bash
python src/build_workbook.py --input data/processed/transactions_full_2010_2011.csv --as-of 2011-12-09 --output workbook/my_full_snapshot.xlsx
```

This creates a new snapshot; it is not a native Excel Power Query refresh. The Python builder stops if the customer count exceeds the 20,000-row formula capacity.

The small adversarial records in tests are synthetic **test fixtures only**; portfolio analytics and benchmark transactions use public real data. The `requirements.txt` specifies compatible version ranges rather than an exact lockfile. When reading an input CSV for use with the Python API, preserve raw text and IDs:

```python
import pandas as pd
from src.rfm_engine import run_rfm_pipeline
transactions = pd.read_csv("data/processed/transactions_baseline_2011_11.csv", dtype=str, keep_default_na=False)
result = run_rfm_pipeline(transactions, as_of_date="2011-11-30")
print(result.reconciliation)
```

Running pytest proves the Python and file-structure checks described in the QA report; it does not run the M language or Microsoft Excel. A Node.js runtime, if available, also runs a simulated-DOM smoke test for the preview buttons; it is skipped otherwise. Browser visual layout is not tested by pytest.

Optional static M syntax and real-browser smoke checks, with Node.js 22+ and network access:

```bash
npm ci --ignore-scripts
npm run check:m
npx playwright install chromium --only-shell
npm run check:browser
```

Chromium may require additional operating-system libraries; follow the Playwright installation guidance and local security policy. The browser smoke test uses a temporary screenshot and does not overwrite the provided capture. The Microsoft Power Query parser checks grammar, not M execution, semantics, source privacy settings, or Excel/Python result parity. The limited headless Chromium test is not a comprehensive accessibility or cross-browser audit.

## Safety and limitations

- Conflicting duplicate transaction IDs quarantine **every** copy; exact duplicates retain the first and quarantine the rest. A primary exception is assigned in documented order. Rows with multiple defects may need further inspection.
- Only eligible purchases/returns and qualifying zero/non-merchandise rows define the customer universe. Other exception-only identities remain outside the RFM table. Amounts are summed in pence; other currencies remain separate.
- Exported untrusted text is escaped for spreadsheet formula injection. Numeric amount cells are numeric; raw amount evidence is text. Do not directly open third-party CSVs in Excel without an appropriate security review.
- Scoring thresholds and operational priorities are demonstrative business assumptions, not validated truth. The dataset is historical and pseudonymous. No contact information, segmentation outreach, deployment or publication is included.
