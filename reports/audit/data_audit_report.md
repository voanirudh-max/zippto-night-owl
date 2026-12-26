# Zippto Night Owl — Phase 1 Data Quality Audit

> Generated from raw files. No source data was modified.

## File inventory

| File | Rows | Columns | Missing cells |
|---|---:|---:|---:|
| `orders.csv` | 340,249 | 15 | 299,820 |
| `customers.csv` | 42,000 | 3 | 0 |
| `experiment_assignment.csv` | 42,000 | 3 | 0 |
| `riders.csv` | 240 | 2 | 0 |
| `stores.csv` | 28 | 3 | 0 |
| `cost_rider_by_hour.csv` | 24 | 2 | 0 |

## Order-level checks

- Raw order rows: **340,249**
- Duplicate rows beyond first by `order_id`: **3,702**
- Duplicate `order_id` groups: **3,702**
- Test rows: **917**
- Raw timestamps ending in Z: **102,224**
- Timestamp parse failures: **0**
- Refund rows: **10,128**
- Refund rows with no candidate parent: **0**

## Join coverage

- order_customer_ids_missing_from_customers: **1**
- order_store_ids_missing_from_stores: **0**
- order_rider_ids_missing_from_riders: **0**
- order_customer_ids_missing_from_assignments: **1**
- orders_with_null_customer_id: **0**
- orders_with_null_store_id: **0**
- orders_with_null_rider_id: **0**

## Review before cleaning

1. Confirm duplicate `order_id` rows are true duplicate events, not legitimate order updates.
2. Confirm `source_system` defines timestamp timezone; do not infer timezone solely from a suffix.
3. Confirm refund `-R` linking and whether multiple/partial refunds are possible.
4. Review `city_variants.csv` before applying canonical city replacements.
5. Confirm the intended treatment of test orders and non-delivered rows for each metric.

## Reproducibility

Re-run the command shown in the script header. The JSON summary and city variant CSV are generated outputs.