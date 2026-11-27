# KPI and segmentation rules

## Contract and scope

- Input grain: **one invoice/transaction per row**, with required columns `transaction_id`, `customer_key`, `purchase_date`, `net_amount`, `currency`, `return_flag`. Additional fields, including `txn_type` and `country`, may be present and participate in duplicate comparison. Use the supplied invoice-grain CSV, not the raw line-level UCI workbook.
- Output grain: **one customer in the eligible segmentation universe**, as of the configured day, in **GBP only**. The observation window starts at the earliest supplied transaction; no artificial rolling lookback is imposed. An optional `country` is descriptive only and takes the first qualifying row in input order, not necessarily the customer's current location.
- Date is an ISO `YYYY-MM-DD` calendar day, inclusive of the as-of day; no timezone or time-of-day interpretation. Future dates are quarantined. Python also accepts a native `datetime.date`/`datetime` input; the CSV/PQ contract is strict ISO text.
- Amounts are plain decimal text, no thousands separators or exponent notation, representable exactly to pence; extra fractional digits are allowed only when all beyond the second are zeros. Reject blank, nonnumeric, nonfinite, fractional-penny, or absolute values greater than GBP 90,000,000,000. The absolute parsed total per currency must not exceed 900,000,000,000,000 pence; processing stops if exceeded to protect Excel numeric precision. An invalid amount is not zero.
- `return_flag` accepts `true/false`, `1/0`, `yes/no`, `y/n`, `t/f`, case-insensitive. A purchase must have a strictly positive amount and `false`; a return must have a strictly negative amount and `true`. Zero is not a purchase. Sign/flag mismatches are quarantined, never silently flipped. The UCI preparation step derives flags from source convention before this validation.
- Only GBP receives an RFM score because the monetary bands below are in GBP. Every other currency and missing currency is quarantined; currency audit totals are shown per currency and are never combined. There is no exchange-rate conversion.

## One primary exception per input row

These rules are evaluated in order, so a row with several problems has the **first** applicable reason. Raw row position starts at 1 after the header. All rows, including duplicates and future rows, take part in duplicate detection before the as-of filter.

1. `MISSING_TRANSACTION_ID`.
2. `CONFLICTING_DUPLICATE_TXN`: two or more rows with the same nonblank ID but different normalized required fields **or any additional field**. Quarantine all rows for that ID, including the first; do not keep a supposedly authoritative version. Invalid date/amount/flag raw values remain part of the signature.
3. `EXACT_DUPLICATE_TXN`: equal after required-field normalization and trimmed additional fields; retain the first in input order for subsequent validation and quarantine every later copy. Input text should be read without type inference to preserve evidence. The quarantined duplicates remain in input financial reconciliation.
4. `MISSING_CURRENCY`, then `CURRENCY_MISMATCH`.
5. `INVALID_OR_MISSING_DATE`, then `FUTURE_DATED_TXN`.
6. `MISSING_CUSTOMER_KEY`.
7. `INVALID_OR_MISSING_NET_AMOUNT`.
8. `INVALID_RETURN_FLAG`.
9. `ZERO_OR_NON_MERCH_AMOUNT`: zero amount, `txn_type=NON_MERCH_ONLY`, or `txn_type=BAD_DEBT_ADJUSTMENT`. These rows do not count in frequency or money. A non-bad-debt zero/non-merchandise row which passes the earlier checks can establish a customer in the universe; bad-debt-only customers cannot.
10. `SIGN_FLAG_MISMATCH`.

A remaining row is either `VALID_PURCHASE` or `VALID_RETURN`. A customer with at least one valid purchase, valid return, or qualifying zero/non-merchandise row appears in the universe. Customers represented **only** by any other quarantined record are excluded from the feature table; their evidence stays in exceptions. Thus `No Valid Purchase` includes return-only and qualifying zero/non-merchandise-only customers, but not all possible invalid identities. An observed return without a purchase is not proof of fraud or a customer lifetime net loss.

## Customer features

For each customer in the universe:

- `first_valid_purchase_date`, `last_valid_purchase_date`: min/max dates of valid positive purchases; blank with none.
- `recency_days`: inclusive as-of date minus last valid purchase date, in calendar days; an as-of-day purchase has recency 0. Blank with no valid purchase.
- `valid_purchase_count` (frequency): count of valid positive invoice IDs after duplicate handling; returns do not add frequency.
- `return_txn_count`: count of eligible negative return transactions.
- `gross_monetary`: sum of eligible positive purchase amounts. `return_monetary`: sum of eligible negative returns. `net_monetary = gross_monetary + return_monetary`; it can be negative or zero. No cross-currency amounts are summed.
- A return may refer to a purchase before the supplied window; there is no invoice matching. Consequently, customer-level net is a windowed merchandise measure, not lifetime value, profit, cash received or a statutory revenue figure.
- `r_score`, `f_score`, `m_score` are 1 to 5 for customers with at least one valid purchase. For customers with none, all three are 0 and `rfm_code` is `000`, regardless of return net. `rfm_code` is a label; no commercial weight is implied.

## Fixed score bands and ties

| Score | Recency, days | Valid purchases | Net monetary, GBP |
|---|---|---|---|
| 5 | 0-14 | 8 or more | 2,000.00 or more |
| 4 | 15-30 | 4-7 | 1,000.00-1,999.99 |
| 3 | 31-90 | 3 | 500.00-999.99 |
| 2 | 91-180 | 2 | 250.00-499.99 |
| 1 | 181 or more | 1 | below 250.00, including zero and negatives |

Endpoints are inclusive. The net <= 0 override below takes precedence over scores. Same numeric value receives the same band; no tied customers are split by rank or row order. These are transparent demonstration assumptions, not validated commercial boundaries or ground truth. In the underlying dataset many customers have frequency 1; equal-count quintiles are not assumed to be well-defined. Recalibrate only with a business owner and rerun QA.

## Deterministic first-match segment waterfall

| Precedence | Segment | Rule after earlier matches are excluded |
|---:|---|---|
| 1 | SEG-08 No Valid Purchase | `valid_purchase_count = 0` |
| 2 | SEG-07 Return-Offset / Net <= 0 | `valid_purchase_count >= 1` and `net_monetary <= 0` |
| 3 | SEG-01 Champions | `R >= 4 and F >= 4 and M >= 4` |
| 4 | SEG-02 Loyal Accounts | `R >= 3 and F >= 3 and M >= 3` |
| 5 | SEG-03 Recent / Promising | `R >= 4` |
| 6 | SEG-04 At-Risk High Value | `R <= 2 and (F >= 4 or M >= 4)` |
| 7 | SEG-05 Cooling / Needs Attention | `R = 3` |
| 8 | SEG-06 Hibernating / Lapsed | all remaining scored customers |

All scored branches after the two overrides have a valid purchase and positive net. `action_priority` is a suggested review workflow, not proof of campaign lift or prescribed contact. The segment summary is displayed in code order, not waterfall precedence order.

## Summary, conservation and security

- Segment customer counts and financial totals are computed from customer rows. Customer share = segment customers / all universe customers. Net share = segment GBP net / total GBP net **only if the total is positive**; otherwise shown as 0. Negative segment net shares and a share over 100% are mathematically possible; a 0 when total net is non-positive means the ratio was not used, not that the segment has no net. Mean net = segment net / customer count, zero for an empty segment. Average recency excludes blanks.
- Reconciliation splits input rows into eligible and exceptions; compares **parsed GBP** input amount to eligible plus exception amount; then compares eligible to customer net, customer to segment net, and universe to segment counts. Unparseable amounts cannot contribute a financial value and are counted in `currency_audit`; row conservation still includes them. See `reports/INDEPENDENT_RECONCILIATION.md`.
- Spreadsheet output escapes untrusted text beginning with `=`, `+`, `-`, `@`, tab, carriage return, newline, or a dangerous prefix after whitespace by adding a literal apostrophe. A leading apostrophe is itself escaped to prevent collisions. Apply this at every export boundary; do not mutate input before grouping. Do not open untrusted input CSVs directly in Excel before a security review. The numeric amount column remains numeric; the raw amount evidence is escaped text. No solution can guarantee safety in every third-party spreadsheet importer.
- `config/rfm_rules.json` drives Python scoring; the corresponding fixed thresholds are mirrored in `power_query/02_CustomerFeatures.pq` and the manual Excel formulas. If business rules change, update all three deliberately and rerun acceptance/parity checks. Power Query parity requires native Excel validation; it has not been executed here.
