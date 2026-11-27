# Power Query installation and refresh guide

## Important: initial state and test boundary

`workbook/excel_rfm.xlsx` opens with a populated baseline snapshot, cached formula results, native chart definitions and no VBA. `workbook/excel_rfm_refreshed_snapshot.xlsx` is a separate Python-built full-data snapshot, not evidence of an Excel refresh. **Neither workbook is pre-connected to Power Query.** Changing `Inputs_Config` alone does not update customer features, exceptions or the first seven reconciliation rows. A one-time manual installation of the six supplied queries is required. The commands below describe the intended setup for **Excel for Windows, Microsoft 365 or Excel 2019+**, with Power Query and `MAXIFS`/`AVERAGEIFS` available. Menu labels may differ by version. Native Excel Desktop installation, refresh, visual rendering and Pivot execution were **not verified** in the Linux build environment; no PivotTable is included.

Work on a copy of the workbook. This setup uses an **absolute file path on the Excel machine**, not the sandbox path or a URL. The source must be a UTF-8 comma-separated, invoice-grain CSV with the six required headers, and decimal points as documented in `KPI_AND_SEGMENTATION_RULES.md`. Do not open untrusted CSVs directly in Excel. Review source trust and privacy policy first.

## 1. Prepare the workbook

1. Copy the entire project folder to the computer with Excel, including `power_query/` and `data/processed/`. Open a **copy** of the baseline `workbook/excel_rfm.xlsx` in the desktop application. The exact clearing ranges below are for this baseline workbook only; the refreshed snapshot has different row counts.
2. On `Inputs_Config`, enter text in `B6` = `2011-11-30`, `B7` = the absolute path to `transactions_baseline_2011_11.csv`, and `B8` = `GBP`. For example, on Windows: `C:\YourFolder\R01\data\processed\transactions_baseline_2011_11.csv` (enter single backslashes in the cell). The cells are formatted as Text; if Excel converts the date, set Text format and re-enter it. Do not enter surrounding quote marks.
3. The output sheets contain static Excel tables. Convert **each existing snapshot table** to a range first: click inside the table, Table Design > Convert to Range. Then use Home > Clear > **Clear Contents** in exactly these regions (do not delete cells, rows or sheets):
   - `customer_features!A4:S4335` (`tblCustomerSnapshot`).
   - `exceptions!A4:K4016` (`tblExceptionSnapshot`).
   - `reconciliation!A4:I11` (`tblReconciliationSnapshot`). Do **not** clear the formula checks in rows 14-17.
   - `currency_audit!A4:I5` (`tblCurrencySnapshot`).
4. Keep `Inputs_Config` table `tblConfig` intact. Keep `segment_summary` and all sheet names intact: its formulas reference fixed sheet coordinates. Temporarily blank summary cells/charts are expected until the queries load.

## 2. Create the six queries in order

For each file below: Data > Get Data > From Other Sources > Blank Query; open Advanced Editor, replace its entire code with the corresponding `.pq` file, then set the **exact query name** in Query Settings before closing. For connection-only queries choose Close & Load To > Only Create Connection. For output queries choose Close & Load To > Table > Existing worksheet and select the specified cell. If Excel's UI defaults to Close & Load, use the drop-down next to it or use the Queries & Connections pane's Load To command. Never load a table over another table or merged title cells.

| Order | Exact query name | File | Load destination |
|---:|---|---|---|
| 1 | `RFM_Parameters` | `power_query/00_Parameters.pq` | Only create connection |
| 2 | `RFM_Transactions_Classified` | `power_query/01_Transactions_Classified.pq` | Only create connection |
| 3 | `RFM_CustomerFeatures` | `power_query/02_CustomerFeatures.pq` | Table at `customer_features!A4` |
| 4 | `RFM_Exceptions` | `power_query/03_Exceptions.pq` | Table at `exceptions!A4` |
| 5 | `RFM_Reconciliation` | `power_query/04_Reconciliation.pq` | Table at `reconciliation!A4` |
| 6 | `RFM_CurrencyIsolation` | `power_query/05_CurrencyIsolation.pq` | Table at `currency_audit!A4` |

The output query column order must remain unchanged. The classified-transactions query forces required-header validation before using the CSV; it expects invoice-grain data rather than the original line-item workbook. Excel query dependencies, formula auto-calculation and chart references must be validated on the target machine. If prompted for source credentials, select the local file method appropriate to your installation. Excel may ask for privacy levels for the workbook and local CSV; use compatible settings allowed by your organization. Do not bypass organizational policy to force a refresh. A Formula Firewall/privacy error requires local policy review, not a change to the analytical result.

## 3. Baseline verification on the target machine

1. Data > Refresh All; wait for all queries to complete; confirm there are no errors in Queries & Connections. Set Formulas > Calculation Options > Automatic and, if needed, run a full calculation.
2. Verify `customer_features` has **4,331** rows, `exceptions` **4,012**, `segment_summary!C17` **4,331**, and `segment_summary!J17` **7,927,324.91 GBP**. Expected transaction counts: **24,885** input, **20,873** eligible. Reconciliation `REC-01` through `REC-10` should show PASS and zero variance.
3. Verify the as-of comparison and the capacity guard on `segment_summary`. Date matching does **not** prove that the source path was refreshed; also inspect Query Refresh status and expected input counts. Inspect `currency_audit` for foreign/missing currencies and unparseable amount counts, and inspect exceptions even when reconciliation passes.
4. Verify the four `Manual_Walkthrough` checks remain PASS. These fixed checks use 12 real historical invoices at 2011-12-09 and do not change with the dashboard.

## 4. Batch refresh demonstration

1. In `Inputs_Config!B7`, replace the baseline path with the absolute path to `transactions_full_2010_2011.csv`. In `B6`, enter `2011-12-09` as text. Do not append the batch to the full file again: it is already included.
2. Data > Refresh All, wait for all output queries, then force a recalculation if necessary. The expected snapshot is **25,900** input rows, **21,785** eligible transactions, **4,115** exceptions, **4,372** customers and **GBP 8,265,476.93** customer net. Net change vs baseline is GBP 338,152.02. Compare `reports/BATCH_DELTA.md` and `reports/batch_delta_by_segment.csv`.
3. Restore the baseline path/date and refresh to return to the original view. If the full file is used with as-of `2011-11-30`, the 1,015 December rows must be quarantined as future rows and the customer result must match the baseline.

The dashboard formulas and charts use customer rows **5 through 20,004**, a maximum of **20,000 customers**. The overflow check and `REC-10` must be PASS before relying on the summary. Larger datasets require revising every fixed formula/chart range and rerunning tests. The prebuilt CSV reports and offline browser preview are generated snapshots; they do not refresh automatically with Excel.

## Troubleshooting

- **No data / old data:** Verify the exact absolute file path, date text, query names, and Refresh All completion. Check that all four outputs loaded to the specified sheets and cells. The date match check is not a source-freshness guarantee.
- **Unknown query name:** Query names are case-sensitive in the M code; create/rename in the specified order.
- **Table overlaps existing data:** Convert the old snapshot table to a range and Clear Contents only in the listed region; do not delete sheet rows and do not overwrite the reconciliation formula block.
- **CSV schema error:** Check UTF-8 encoding, unique exact headers and required fields. The original UCI line workbook is not accepted directly.
- **Unexpected quarantine:** Review precedence, primary exception reason, `raw_net_amount`, as-of date, single GBP policy and sign/flag consistency. Conflicting duplicate IDs quarantine every copy.
- **Amount check passes but data is missing:** Financial checks use only parseable amounts. Inspect the unparseable count and input row conservation; a PASS alone is not evidence of source completeness.
- **Different results after rule edits:** The Python config, M script, and manual formulas contain mirrored thresholds. Synchronize and validate each separately. Rebuild the static outputs.
