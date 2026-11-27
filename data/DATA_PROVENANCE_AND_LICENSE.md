# Data provenance, attribution, transformations and license

## Source

- Dataset: **Online Retail**, UCI Machine Learning Repository, dataset ID 352.
- Creator: **Daqing Chen**, London South Bank University. Donated 2015-11-05.
- Dataset landing page: https://archive.ics.uci.edu/dataset/352/online+retail
- Dataset DOI: https://doi.org/10.24432/C5BW33
- Official download: https://archive.ics.uci.edu/static/public/352/online+retail.zip
- License listed by UCI: **Creative Commons Attribution 4.0 International (CC BY 4.0)**, https://creativecommons.org/licenses/by/4.0/ . The dataset is reused with attribution. The analysis and processed invoice CSVs are adaptations; no endorsement by the dataset creator or UCI is implied. Consult the license for its full terms.
- The source consists of real transactions of a UK-based non-store online retailer between 2010-12-01 and 2011-12-09. Unit prices are in pounds sterling. The source is historical, not a current sales feed.
- `data/data_manifest.json` records the archive and workbook SHA-256, transformed-file hashes, line counts and control totals. The raw archive is not bundled. To recreate existing processed CSVs using the full technical project, back them up first and run `python src/prepare_uci_data.py --force`. The recorded source workbook was parsed directly, not replaced with a cached CSV.

## Material changes made

1. Read the original eight columns from `Online Retail.xlsx`: `InvoiceNo`, `StockCode`, `Description`, `Quantity`, `InvoiceDate`, `UnitPrice`, `CustomerID`, `Country`.
2. Remove **5,268 identical line rows** across those fields, leaving 536,641 of 541,909. Source duplicates can also represent legitimately repeated identical order lines; this is an explicit analytical assumption, not a proven error. Original raw gross is GBP 9,747,747.93; after line de-duplication it is GBP 9,726,006.95, a GBP 21,740.98 decrease. Use a different policy only with documented owner approval and rebuild all artifacts.
3. Calculate line value `Quantity * UnitPrice` and round each line to two decimal places with pandas/NumPy rounding before invoice aggregation. Four deduplicated source lines have a fractional-penny value of GBP 0.001 each and round to zero under this policy; the raw source gross control is rounded only after summing. Treat the following stock codes as non-merchandise: `POST`, `DOT`, `M`, `m`, `C2`, `D`, `S`, `BANK CHARGES`, `AMAZONFEE`, `CRUK`, `B`, `PADS`. This business choice can exclude shipping, manual adjustments and other charges. On the full snapshot, non-merchandise totals **GBP -45,997.02**; therefore merchandise net GBP 9,772,003.97 is higher than all-in invoice net GBP 9,726,006.95. No claim of statutory revenue is made.
4. Verify every invoice has a single customer key, calendar date and country; the builder stops on a conflict instead of arbitrarily choosing a value. Group lines to one `transaction_id`/invoice, keeping merchandise `net_amount`, original all-in invoice amount, excluded non-merchandise amount, line counts, country and transaction type for audit. `purchase_date` is date-only, with no timezone conversion.
5. Format the original numeric `CustomerID` as `CUST-<ID>`; blank IDs stay blank. This is a label, not a privacy guarantee. Set `currency` to `GBP` based on the source documentation. A `C` invoice prefix denotes a cancellation; negative merchandise invoices are also flagged as returns. An `A` prefix is marked as a bad-debt adjustment and excluded from scoring. Returns are netted against the same customer, not matched to original invoices, because the input does not supply reliable linkage.
6. Save the 25,900 invoices in `transactions_full_2010_2011.csv`; partition into 24,885 invoices dated through 2011-11-30 and 1,015 dated 2011-12-01 through 2011-12-09. These are real records. The 12-row workbook walkthrough is a real subset of these invoices, not manufactured business data. Tiny deliberately fabricated edge cases exist only in automated tests and are labeled as such.

## Reproducibility and handling

For a rebuild, use the commands in the root README of the full technical project; the presentation handoff includes the processed data but not the Python source. The source URL is subject to availability; if the source changes, compare its SHA-256 against the recorded manifest and investigate changed control totals. The preparation script records the archive hash but does not authenticate the publisher beyond HTTPS and the recorded source URL. Raw downloads are retained under `data/raw` and excluded from the project archive. The script does not delete existing raw files. Check their provenance and hashes before reuse; remove them manually only after review.

Customer IDs are pseudonymous source identifiers, not validated identities. Never merge this historical dataset with customer contact information, or infer individual behavior beyond these observed records, without proper permission and a separate privacy review.
