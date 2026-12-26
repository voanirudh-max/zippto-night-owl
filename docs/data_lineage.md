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