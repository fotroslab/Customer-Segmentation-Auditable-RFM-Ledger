# Execution and QA status

Status date: 2026-11-27. Environment: Linux sandbox, Python 3, no Microsoft Excel or LibreOffice executable. Paths below are relative to the full technical project root. The client presentation archive contains a selected subset; use the full project archive for all paths.

## Completed

- `data/processed/transactions_baseline_2011_11.csv`: 24,885 real UCI-derived invoice rows.
- `data/processed/transactions_batch_2011_12.csv`: 1,015 held-out real invoice rows.
- `data/processed/transactions_full_2010_2011.csv`: 25,900 real invoice rows; hashes and source metadata in `data/data_manifest.json`.
- `workbook/excel_rfm.xlsx`: baseline workbook, live summary formulas, charts, customer and exception snapshots, formula-cache values, manual real-data benchmark and reconciliation.
- `workbook/excel_rfm_refreshed_snapshot.xlsx`: separately generated full-data Python snapshot with 4,372 customers and GBP 8,265,476.93 net. Neither workbook contains a preinstalled Power Query connection; the second is not evidence of an Excel refresh.
- `power_query/00_Parameters.pq` through `05_CurrencyIsolation.pq`: six query scripts supplied for manual Excel installation.
- `docs/index.html` and `browser_preview.html`: identical, self-contained generated presentations with baseline and full-data views, responsive charts and equal-size snapshot controls. `assets/browser_preview_desktop.png` is an actual headless Chromium capture of the website, not Excel.
- `docs/RFM_Portfolio_Report.pdf`: three-page A4 portfolio report generated from the real snapshots. `assets/portfolio_report_page1.png` is a browser-rendered image of its first report page, not an Excel screenshot. Four other analytical PNGs remain in `assets/`.
- `docs/RFM_Project_Walkthrough.pdf`: eight-page A4 guide covering the real data, transformations, RFM rules, results, workbook sheets, verification boundaries and fair comparisons. `assets/project_walkthrough_cover.png` is a browser-rendered cover, not an Excel screenshot. `docs/GITHUB_UPLOAD_GUIDE.md` explains the complete repository layout and optional Pages deployment.
- `R01_client_handoff.zip`, supplied alongside the full project: presentation-focused bundle with both workbooks, query scripts, processed public data and relevant guides. Private planning documents and development tests are kept outside the bundle.
- `reports/INDEPENDENT_RECONCILIATION.md`, `independent_audit_*.csv`, `BATCH_DELTA.md`, segment/customer CSVs, transition table and `ARTIFACT_SHA256.txt` project-file hash manifest.
- `docs/KPI_AND_SEGMENTATION_RULES.md`, `POWER_QUERY_AND_REFRESH_GUIDE.md`, `CASE_STUDY.md`, `DEPLOYMENT.md`, `GITHUB_UPLOAD_GUIDE.md`, and `data/DATA_PROVENANCE_AND_LICENSE.md`.

## Tested in the sandbox

- `pytest -q` in the full project root: **84 passed**; captured output: `reports/PYTEST_RESULTS.txt`. Boundary and tie behavior, duplicates including conflicting copies, missing and invalid values, signs, zero, returns, no-purchase universe, future dates, GBP isolation, pence precision, formula injection, repeatability and batch changes are covered with explicitly labeled small synthetic unit-test fixtures and real public-data integration tests. Both website snapshots and the eight-page guide are compared to actual project results, and the client bundle is checked for its contents and exclusion of private and test files.
- Three independently recomputed public-data audit scenarios: baseline, full data at the baseline as-of date, full data at the refreshed as-of date. Each reports **11/11 PASS**. Baseline/full feature equivalence at the old as-of and exclusion of 1,015 future rows were checked.
- Workbook formula presence and cached results were read back using openpyxl in formula and `data_only` modes; two chart XML files point to `segment_summary` cells and carry numeric caches. XML was parsed structurally. This is not spreadsheet recalculation or native chart rendering.
- Node.js executed the offline preview script with a simulated DOM for both snapshot buttons. Additionally, `tests/browser_smoke.cjs` passed in offline headless Chromium 143 (Playwright 1.57.0): checked desktop 1440x950 and mobile 390x844 and 320x844 page-width bounds, metric and chart-row fit, equal-sized snapshot controls, the visible disclosure, chart values, clicks and Enter activation. A desktop website capture is saved in `assets/browser_preview_desktop.png`. These checks are not a full accessibility audit or Excel test.
- The concise report and complete guide were generated in Chromium and inspected as three-page and eight-page A4 files, respectively. Automated PDF text checks compare all eight baseline segment rows and eight change rows against the real-data CSV reports; check the guide's data counts, exception reasons, sheet names, rule labels and audit status; and verify source links, stated limitations and page dimensions. PNG dimensions and archive integrity were checked. Physical printing and other PDF readers were not tested.
- `src/check_m_syntax.cjs` using Microsoft `@microsoft/powerquery-parser` 6.0.0 and Node.js 22.23.5 parsed all six M scripts successfully. Output: `reports/M_SYNTAX_CHECK.txt`. This is a static grammar check only: it does not resolve names, execute M, verify query semantics, or establish Excel/Python parity.
- Browser smoke output: `reports/BROWSER_SMOKE_CHECK.txt`.
- Source archive/workbook were downloaded, the workbook was parsed directly, manifest SHA-256 hashes were recorded, and CSV partition/hashes were verified. No claim is made that this proves the source is complete.
- The test suite checks project-authored text, filenames, image metadata, and decoded workbook XML for consistent portable character encoding. Transient dependencies and caches are excluded.

## Untested / unverified

- **Native Excel Desktop Power Query:** query import, privacy/firewall behavior, path change, Refresh All, M/Python result parity and Excel formula recalculation are **Unverified**. The delivered workbook is not connected by default. Desktop setup and expected results are documented in `docs/POWER_QUERY_AND_REFRESH_GUIDE.md`.
- **Pivot execution:** **Unverified / not applicable to the delivered workbook**, because no PivotTable was built. No Pivot capability is claimed.
- **Desktop Excel rendering, printer layout and native chart refresh:** **Unverified**. XML chart references and caches are structural evidence only.
- **Cross-browser coverage, full keyboard navigation and screen-reader testing:** **Unverified**. A limited offline headless Chromium rendering and button-keyboard smoke test passed; it is not a comprehensive accessibility audit.
- **Physical PDF printing and other PDF readers:** **Unverified**. Chromium generated the PDF and its A4 structure, text and layout were inspected digitally.
- **GitHub Pages or Netlify publication and public URL:** **Unverified**; deployment was not requested and was not performed.

## Blocked / owner action needed

- Excel Desktop native validation is blocked in this environment by the absence of a licensed Microsoft Excel runtime. An owner with a compatible Excel installation must install the scripts, refresh both scenarios, inspect the expected results and record the Excel version and actual outcome.
- Public repository creation, Git commit/push, Pages deployment and account/profile changes are intentionally not performed; owner authorization and account access would be required.
