# Batch refresh delta

Actual historical UCI invoice-grain data; a baseline plus the held-out December batch. These reports are generated snapshots, not evidence of a native Excel refresh.

- Baseline: 24,885 invoices, as of 2011-11-30; 4,331 customers; net GBP 7,927,324.91.
- Held-out batch: 1,015 invoices, 2011-12-01 through 2011-12-09.
- Combined: 25,900 invoices, as of 2011-12-09; 4,372 customers; net GBP 8,265,476.93.
- Net change: GBP 338,152.02; customer-universe change: +41 new, -0 removed; 536 existing customers changed segments.
- Changing as-of also changes recency for existing customers; changes are not attributable only to the new transactions.
- `batch_delta_by_segment.csv` contains all eight segment deltas. `batch_segment_transition_matrix.csv` contains movements including `NOT_IN_UNIVERSE`.
