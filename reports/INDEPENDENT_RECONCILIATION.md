# Independent reconciliation report

Checks below are recomputed from the processed public CSV using a separate Pandas/Decimal filter, not copied from the RFM classifier. Preconditions: unique transaction IDs, valid ISO dates and flags, GBP only. Adversarial inputs are covered by pytest, not this dataset-specific audit. All monetary integer values in the audit CSVs are pence.

| Scenario | Input | Eligible | Quarantined | Customers | Customer net GBP | Checks |
|---|---:|---:|---:|---:|---:|---|
| Baseline; as-of 2011-11-30 | 24,885 | 20,873 | 4,012 | 4,331 | 7,927,324.91 | 11/11 PASS |
| Full input; as-of 2011-11-30 | 25,900 | 20,873 | 5,027 | 4,331 | 7,927,324.91 | 11/11 PASS |
| Refreshed; as-of 2011-12-09 | 25,900 | 21,785 | 4,115 | 4,372 | 8,265,476.93 | 11/11 PASS |

Full input at the baseline as-of date excludes 1,015 future rows; its customer features equal the baseline exactly.
Amounts exclude freight/service stock codes; see the provenance document. Input-to-output conservation is for parsed amounts in a single currency, not a claim that every original line is customer-attributable.

## Baseline exception reasons

| Primary reason | Rows |
|---|---:|
| MISSING_CUSTOMER_KEY | 3,616 |
| ZERO_OR_NON_MERCH_AMOUNT | 396 |

## Refreshed exception reasons

| Primary reason | Rows |
|---|---:|
| MISSING_CUSTOMER_KEY | 3,710 |
| ZERO_OR_NON_MERCH_AMOUNT | 405 |

## Scope limits

- Every input row receives one primary reason according to the documented precedence; multiple faults can coexist.
- Parsed monetary reconciliation cannot assign a value to missing or malformed amounts; the currency audit counts these separately.
- Two future-sensitive checks are tested independently. Native Excel / Power Query execution is not established by these reports.
- De-duplicating identical UCI line rows is an explicit analytical assumption, not proof that the original rows were erroneous.
