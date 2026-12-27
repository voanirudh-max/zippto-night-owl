# Zippto Night Owl — Metrics & Unit Economics Specification

## 1. Analysis scope

- Business: Zippto 10-minute grocery delivery.
- Night window: 00:00–04:00 IST.
- Day window: All other hours.
- Launch date: 28 September 2026, 00:00 IST.
- Financial analysis includes delivered orders within the post-launch period.

## 2. Revenue calculations

### Gross Merchandise Value (GMV)
Sum of the merchandise value of delivered orders.

`GMV = SUM(gmv)`

### Net revenue before refunds

The cost sheet specifies a 22% gross margin on goods.

`Order net revenue = 22% × (GMV − discount) + delivery fee`

### Refund impact

Refund transactions are linked to their original orders using `parent_order_id`.

`Refund impact = 22% × (refund GMV − refund discount) + refund delivery fee`

Refund amounts are negative and reduce revenue.

`Net revenue after refunds = Order net revenue + Refund impact`

## 3. Operating costs

### Rider cost

Each order is assigned the rider cost corresponding to its order hour using `cost_rider_by_hour.csv`.

`Rider cost = SUM(rider cost per order)`

### Packaging cost

`Packaging cost = Delivered orders × ₹7`

### Night store operating cost

Night-enabled stores incur ₹2,300 per store per calendar night, from launch onward.

`Night store cost = ₹2,300 × eligible store-night slots`

The store-night calculation must include zero-order nights.

## 4. Contribution margin

`Contribution margin = Net revenue after refunds − Rider cost − Packaging cost − Night store cost`

### Contribution margin per order

`Contribution margin per order = Total contribution margin / Delivered orders`

## 5. Refund reconciliation

- Total refund transactions: 10,005.
- Refund transactions matched to delivered orders: 10,005.
- Unmatched refund transactions: 0.
- Duplicate refund transaction IDs: 0.
- Post-launch linked refund transactions: 5,677.
- Unique post-launch refunded orders: 5,677.
- Post-launch orders with multiple refunds: 0.
- Post-launch refund GMV: −₹18,27,801.03.

## 6. Preliminary day/night findings

| Metric | Day | Night |
|---|---:|---:|
| Delivered orders | 144,383 | 29,343 |
| Net revenue after refunds | ₹1,97,36,432.55 | ₹32,53,201.95 |
| Rider cost | ₹50,26,270 | ₹17,01,894 |
| Packaging cost | ₹10,10,681 | ₹2,05,401 |
| Night store cost | ₹0 | ₹20,60,800 |
| Contribution margin | ₹76,51,792.89 | −₹7,14,893.05 |
| Contribution margin per order | ₹53.00 | −₹24.36 |

## 7. Important interpretation

Night operations currently show negative contribution margin. This is an operational finding, not by itself a recommendation to discontinue the service. Further analysis should investigate differences by city, store and operating hour.

## 8. Audit caveat

These figures are based on the current cleaned dataset and must be reconciled against the source files and final pipeline before submission. Refund linkage has been verified; other financial assumptions and joins should remain documented and auditable.

### Refund revenue treatment

Refund transactions are stored separately from original orders. Each refund is linked to its original order through `parent_order_id`.

The dataset records refund GMV as a negative amount. Refund discounts and delivery fees are zero in the inspected refund records.

The same revenue formula specified in `cost_sheet.json` is applied to refund transactions:

`Refund revenue impact = 22% × (Refund GMV − Refund discount) + Refund delivery fee`

Because refund GMV is negative, the resulting refund revenue impact is negative.

Refund transactions are grouped by `parent_order_id` and linked to the corresponding delivered order. Their negative revenue impact is added to the original order's revenue.

**Reconciliation results:**
- Total refund transactions: 10,005
- Refunds linked to delivered orders: 10,005
- Unmatched refunds: 0
- Post-launch linked refund transactions: 5,677
- Unique post-launch refunded orders: 5,677
- Post-launch refund GMV: −₹18,27,801.03
- Post-launch refund revenue impact: approximately −₹4,14,212

**Audit caveat:** The calculation follows the supplied cost-sheet revenue definition. The dataset does not independently establish whether each refund is full or partial.