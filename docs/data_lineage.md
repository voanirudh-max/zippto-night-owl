# Data Lineage & Cleaning Ledger

## Cross-source duplicate investigation

- Cross-source order IDs: 1,547
- Each ID appears exactly twice: once in `app` and once in `legacy_pos`.
- All 13 tested business fields match after timezone and city normalization.
- App timestamps are interpreted as `Asia/Kolkata`.
- Legacy POS timestamps are converted from UTC to `Asia/Kolkata`.
- No mismatches were found in the tested fields.
- No unmapped city values remained after normalization.

### Decision

Treat these 1,547 pairs as duplicate representations of the same underlying orders.

Retain one canonical record per `order_id`, preferentially the `app` record, while preserving the original raw data.

### Reason

Counting both records would inflate order volume and business metrics.

## Refund Transaction Reconciliation

- Refund source: refund_transactions.csv
- Refund transaction key: order_id
- Original order key: parent_order_id
- Refund transaction count: 10,005
- Unique refund IDs: 10,005
- Matched refunds: 10,005
- Unmatched refunds: 0
- Duplicate refund IDs: 0
- Refund GMV total: -₹3,374,553.45
- Refunds exceeding original order GMV: 0

Refund transactions are linked to their original orders using
parent_order_id. Refund GMV is kept separate from the original
order records to prevent double-counting.
The refund transaction's order_id is a separate refund ID
(with an -R suffix), while parent_order_id identifies the
original customer order.