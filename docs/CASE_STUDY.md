# Case study | Customer segmentation with an auditable ledger

**Self-initiated portfolio concept / planned demo; not a client engagement.**  
Builder: fotroslab. Source: UCI Online Retail, Daqing Chen, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/); [dataset and attribution](../data/DATA_PROVENANCE_AND_LICENSE.md).

## The question

How can an analyst give an operations team a readable customer-level view of recency, purchase frequency and net purchase value without hiding returns or treating missing and conflicting records as clean observations?

## Approach

Prepare the real UCI line-item history as a one-invoice-per-row CSV. Establish a fixed as-of date and a GBP-only monetary scope. Classify each input row into eligible purchases, eligible returns or a documented primary exception. Build customer features in pence, then score each customer against fixed thresholds and assign one of eight segments using a transparent waterfall. Cross-check input, exceptions, customer totals and summary totals; show the remaining uncertainty instead of inferring missing identities.

The deliverable is a macro-free Excel snapshot with formula-linked summary and native charts, an isolated 12-invoice real-data walkthrough, a separately generated reconciliation, a browser presentation and Power Query scripts for a manual desktop installation. It is **not pre-connected**, and native desktop Power Query refresh and rendering remain unverified. No PivotTable is included.

## Observations from the baseline, as of 2011-11-30

- 4,331 identified customers in the defined universe and GBP 7,927,324.91 in eligible net merchandise value. 4,012 invoice rows were quarantined; 3,616 of those lack customer identity and 396 are zero/non-merchandise or bad-debt records after precedence.
- 1,178 customers are classified as Hibernating / Lapsed. Their historical status should be reviewed, not treated as proof of churn.
- 818 Champions account for GBP 5,160,399.06 of the observed eligible net, subject to the stated thresholds, window and exclusions.
- 13 customers fall in Return-Offset / Net <= 0 and 38 in No Valid Purchase. These are distinct accounting/coverage situations; neither should be silently removed or described as standard positive-value segments.
- The separate real December batch contains 1,015 invoices. The full-input, later-as-of snapshot has 4,372 customers and GBP 8,265,476.93 net. For the 4,331 pre-existing customers, 536 segment assignments change; aging as well as transactions can cause a change. See [batch delta](../reports/BATCH_DELTA.md).

## Decision use and limits

The priority labels can structure an analyst's review queue, subject to business approval. They do not tell anyone to contact a person, establish suitability for a campaign, or demonstrate an improvement in sales. Returns cannot be linked reliably to an original invoice, so they are netted by customer within the supplied window. The fixed bands are illustrative, not objectively optimal; `country` is the first qualifying source-row label, not verified location. Raw exact-line de-duplication is a documented assumption which may remove legitimate repeated identical lines.

Quality evidence is in [the independent audit](../reports/INDEPENDENT_RECONCILIATION.md) and [execution status](../reports/EXECUTION_AND_QA_STATUS.md). A PASS shows conservation under the specified rules, not that source data is complete or the rules are commercially valid. Native Excel/Desktop validation remains the handoff gate.
