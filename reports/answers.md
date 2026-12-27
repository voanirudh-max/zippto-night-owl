# Zippto Night Owl — 12 Questions: Answers & Query Reference

**Analysis scope:** delivered orders since launch, unless a question explicitly asks for all 16 weeks or raw-data quality.
**Launch date:** 2026-09-28 00:00 IST.
**Night definition:** 00:00–03:59 IST (hours 0, 1, 2, 3). All other hours are Day.
**Currency:** INR (₹).

> **Reproducibility note:** The answers below are the verified outputs from the cleaned project data. The snippets show the pandas aggregation logic against the processed CSVs. Run them from the repository root with the project's `.venv` active. Column names reflect the processed tables used in this analysis. For Q10–Q11, use the raw `orders.csv` and the cleaning audit. For Q12, retain every assigned customer in the denominator, including customers with zero delivered night orders.

## Answer summary

| Q | Answer | Key interpretation |
|---|---|---|
| 1 | **316,981** delivered orders | Cleaned delivered-order count across all 16 weeks. |
| 2 | Bengaluru **₹3,21,23,771.74**; Mumbai **₹2,91,64,027.49**; Gurugram **₹1,70,17,372.66**; Hyderabad **₹1,68,15,852.52** net GMV | Bengaluru ranks first by net GMV since launch. |
| 3 | **16.89%** | Night orders are about one-sixth of delivered orders since launch. |
| 4 | Day **₹575.30**; Night **₹475.08** | Night AOV is **₹100.22 (17.42%) lower** than Day. |
| 5 | Day **66.58%**; Night **80.31%** | Night on-time performance is **13.73 percentage points higher**. |
| 6 | Day **+₹94.88/order**; Night **−₹24.36/order** | Night delivery is contribution-negative under the specified cost allocation. |
| 7 | **Hyderabad, −₹54.67/night order** | Hyderabad has the most negative night contribution margin per order. |
| 8 | **85.72%** | 7,687 of 8,968 customers with a night order placed at least two night orders. |
| 9 | Day **1.81%**; Night **2.72%** | Night refund rate is **0.91 percentage points higher**. |
| 10 | **3,702** duplicate order rows removed | Duplicate order IDs were identified and duplicate rows removed during cleaning. |
| 11 | **102,224** raw rows with UTC `Z` timestamps | These are legacy POS timestamps requiring UTC-to-IST conversion. |
| 12 | Control **0.6501**; Free delivery **0.7467** night orders per assigned user; observed lift **+14.85%** | Order frequency increased in treatment, while experiment economics worsened. Causal interpretation depends on validated random assignment. |

---

## Q1. How many delivered orders are there after cleaning across all 16 weeks?

**Answer: 316,981 delivered orders.**

**Query (pandas):**

```python
import pandas as pd
orders = pd.read_csv("data/processed/delivered_orders.csv")
# This processed table already contains cleaned delivered orders only.
print(len(orders))
```

**How to explain it:** This is the count after cleaning and restricting the dataset to delivered orders. It covers the full 16-week dataset, not only the post-launch period.

---

## Q2. What is net GMV by city since launch, ranked highest to lowest?

**Answer:**

| Rank | City | Net GMV |
|---:|---|---:|
| 1 | Bengaluru | ₹3,21,23,771.74 |
| 2 | Mumbai | ₹2,91,64,027.49 |
| 3 | Gurugram | ₹1,70,17,372.66 |
| 4 | Hyderabad | ₹1,68,15,852.52 |

**Query logic (pandas):**

```python
orders = pd.read_csv("data/processed/delivered_orders.csv")
refunds = pd.read_csv("data/processed/refund_transactions.csv")
post = orders[orders["since_launch"].astype(str).str.lower().eq("true")]
joined = post[["order_id", "city", "gmv"]].merge(
    refunds[["parent_order_id", "gmv"]],
    left_on="order_id", right_on="parent_order_id", how="left",
    suffixes=("_order", "_refund")
)
joined["refund_gmv"] = joined["gmv_refund"].fillna(0)  # refund rows are negative
result = joined.groupby("city").agg(
    gross_gmv=("gmv_order", "sum"), refund_gmv=("refund_gmv", "sum")
)
result["net_gmv"] = result["gross_gmv"] + result["refund_gmv"]
print(result.sort_values("net_gmv", ascending=False).round(2))
```

**How to explain it:** Refund transactions are linked to their original delivered order using `order_id` and `parent_order_id`. Since refund GMV is stored as a negative amount, adding it to gross GMV gives net GMV.

---

## Q3. What share of delivered orders since launch are Night orders?

**Answer: 16.89%.** (29,343 Night orders out of 173,726 delivered orders.)

**Query (pandas):**

```python
orders = pd.read_csv("data/processed/delivered_orders.csv")
post = orders[orders["since_launch"].astype(str).str.lower().eq("true")]
print((post["period"].eq("Night").sum() / len(post) * 100).round(2))
```

**How to explain it:** The denominator includes all delivered orders since the launch date. Night is defined using the normalized IST order timestamp, with hours 0–3 classified as Night.

---

## Q4. What is the AOV (GMV) for Night versus Day since launch?

**Answer:** Day **₹575.30**; Night **₹475.08**. Night AOV is **₹100.22 lower**, or approximately **17.42% lower** than Day.

**Query (pandas):**

```python
orders = pd.read_csv("data/processed/delivered_orders.csv")
post = orders[orders["since_launch"].astype(str).str.lower().eq("true")]
print(post.groupby("period").agg(orders=("order_id", "count"), gmv=("gmv", "sum")))
print((post.groupby("period")["gmv"].sum() / post.groupby("period")["order_id"].count()).round(2))
```

**How to explain it:** AOV is gross merchandise value divided by delivered-order count. The calculation compares average basket value, not revenue or contribution margin.

---

## Q5. What percentage of orders were delivered on time, Night versus Day?

**Answer:** Day **66.58%**; Night **80.31%**. Night is **13.73 percentage points higher**.

**Query logic (pandas):**

```python
orders = pd.read_csv("data/processed/delivered_orders.csv")
post = orders[orders["since_launch"].astype(str).str.lower().eq("true")].copy()
post["on_time"] = post["delivered_minutes"] <= post["promised_minutes"]
print((post.groupby("period")["on_time"].mean() * 100).round(2))
```

**How to explain it:** An order is on time when actual delivery minutes are less than or equal to promised delivery minutes. This is a rate, so it compares the proportion on time in each period.

---

## Q6. What is contribution margin per order, Night versus Day, since launch?

**Answer:** Day **+₹94.88/order**; Night **−₹24.36/order**.

**Query (pandas):**

```python
unit = pd.read_csv("data/processed/unit_economics_orders.csv")
post = unit[unit["since_launch"].astype(str).str.lower().eq("true")]
print(post.groupby("period").agg(
    orders=("order_id", "count"),
    total_contribution_margin=("contribution_margin", "sum")
).assign(cm_per_order=lambda x: x["total_contribution_margin"] / x["orders"]).round(2))
```

**How to explain it:** Contribution margin is calculated after the specified revenue adjustments and variable/allocated costs: rider cost, packaging, and Night store cost. Day orders carry zero Night store cost. The Night result is negative after including the fixed Night store cost allocation.

---

## Q7. Which city has the most negative contribution margin per Night order?

**Answer: Hyderabad at −₹54.67 per Night order.**

| City | Night orders | Total Night CM | CM / Night order |
|---|---:|---:|---:|
| Hyderabad | 5,061 | −₹2,76,700.42 | **−₹54.67** |
| Gurugram | 5,239 | −₹2,80,221.90 | −₹53.49 |
| Mumbai | 8,973 | −₹1,10,717.87 | −₹12.34 |
| Bengaluru | 10,070 | −₹47,252.86 | −₹4.69 |

**Query (pandas):**

```python
unit = pd.read_csv("data/processed/unit_economics_orders.csv")
post_night = unit[
    unit["since_launch"].astype(str).str.lower().eq("true") & unit["period"].eq("Night")
]
city = post_night.groupby("city").agg(
    night_orders=("order_id", "count"), total_cm=("contribution_margin", "sum")
)
city["cm_per_order"] = city["total_cm"] / city["night_orders"]
print(city.sort_values("cm_per_order").round(2))
```

**How to explain it:** Rank cities by average Night contribution margin, not by total loss. Hyderabad has the lowest per-order result, narrowly worse than Gurugram.

---

## Q8. What is the Night repeat rate since launch?

**Answer: 85.72%.** Of 8,968 customers with at least one Night order, 7,687 placed two or more Night orders.

**Query logic (pandas):**

```python
orders = pd.read_csv("data/processed/delivered_orders.csv")
night = orders[
    orders["since_launch"].astype(str).str.lower().eq("true") & orders["period"].eq("Night")
]
per_customer = night.groupby("customer_id")["order_id"].nunique()
repeat_rate = (per_customer.ge(2).sum() / per_customer.ge(1).sum()) * 100
print(per_customer.ge(2).sum(), per_customer.ge(1).sum(), round(repeat_rate, 2))
```

**How to explain it:** The denominator is customers who made at least one Night order. The numerator is customers among them who made at least two Night orders. It is not the share of all app customers who repeat.

---

## Q9. What is refund rate (refunded GMV as a percentage of GMV), Night versus Day?

**Answer:** Day **1.81%**; Night **2.72%**. Night is **0.91 percentage points higher**.

**Query (the command used for the verified result):**

```python
import pandas as pd
o = pd.read_csv("data/processed/delivered_orders.csv")
r = pd.read_csv("data/processed/refund_transactions.csv")
o = o[o.since_launch.astype(str).str.lower() == "true"]
x = o[["order_id", "period", "gmv"]].merge(
    r[["parent_order_id", "gmv"]], left_on="order_id", right_on="parent_order_id",
    how="left", suffixes=("_order", "_refund")
)
x["refund_gmv"] = x.gmv_refund.fillna(0).abs()
s = x.groupby("period").agg(gmv=("gmv_order", "sum"), refunded_gmv=("refund_gmv", "sum"))
s["refund_rate_pct"] = s.refunded_gmv / s.gmv * 100
print(s.round(2))
```

**How to explain it:** Refund GMV is linked to the parent order and expressed as a positive magnitude for the numerator. Gross delivered-order GMV is the denominator. Night has the higher refunded-GMV share.

---

## Q10. How many duplicate order rows were removed?

**Answer: 3,702 duplicate order rows (3,702 duplicate order IDs identified).**

**Query / audit logic:**

```python
import pandas as pd
raw = pd.read_csv("data/raw/orders.csv")
print("Duplicate order rows:", raw.duplicated(subset=["order_id"], keep="first").sum())
```

**How to explain it:** `order_id` is the order-level key. Keeping the first occurrence and removing subsequent rows prevents duplicate orders from inflating business metrics. The reported cleaning audit identified 3,702 duplicate order IDs/rows.

---

## Q11. How many raw rows contain UTC timestamps?

**Answer: 102,224 raw rows contain UTC `Z`-stamped timestamps.**

**Query / audit logic:**

```python
import pandas as pd
raw = pd.read_csv("data/raw/orders.csv")
# The raw audit identifies legacy POS timestamps by their trailing Z marker.
print(raw["created_at"].astype(str).str.endswith("Z").sum())
```

**How to explain it:** The `Z` suffix denotes UTC timestamps. These legacy POS values must be parsed as UTC and converted to Asia/Kolkata before deriving the business date, hour, and Day/Night period. App timestamps were treated as IST-naive based on the source-system rules in the dataset README.

---

## Q12. What is Night orders per assigned user for Free delivery versus Control, and what is the percentage lift?

**Answer:**

| Group | Assigned users | Night-order users | Night orders | Night orders / assigned user |
|---|---:|---:|---:|---:|
| Control | 20,902 | 4,426 | 13,589 | **0.6501** |
| Free delivery | 21,098 | 4,542 | 15,754 | **0.7467** |

**Observed lift: +14.85%.**

**Calculation:**

```python
control_rate = 13589 / 20902
free_delivery_rate = 15754 / 21098
lift_pct = (free_delivery_rate / control_rate - 1) * 100
print(round(control_rate, 6), round(free_delivery_rate, 6), round(lift_pct, 2))
```

**How to explain it:** The denominator is all users assigned to each experiment group, not only users who placed an order. Users with zero delivered Night orders remain in the denominator. This is an intention-to-treat-style rate comparison.

**Experiment caveat:** The measured difference is an observed +14.85% lift. Pre-experiment order and GMV averages were similar between groups, and the assignment counts were checked, but the README does not document the randomization mechanism. Therefore, describe the result as an observed treatment-control difference unless the assignment process can be independently validated.

**Business interpretation:** The free-delivery group generated more Night orders, but its Night contribution margin per assigned user was **−₹26.69**, compared with **−₹7.26** for Control. The difference was **−₹19.43 per assigned user**. Do not recommend scaling blanket free delivery based on order uplift alone. Evaluate targeted offers, minimum basket thresholds, and incremental contribution. Also distinguish the fixed Night store cost allocation from avoidable marginal cost.

---

## Important metric and data-quality notes for the walkthrough

1. **Time zones:** App timestamps are IST-naive; legacy POS timestamps marked with `Z` are UTC and must be converted to IST. Period classification must happen after timezone normalization.
2. **Order grain:** `order_id` is the order key. Remove duplicate order rows before calculating counts, GMV, or rates.
3. **Refund grain:** Refunds are separate negative transactions. Link them to the delivered parent order through `parent_order_id`; do not count refund rows as delivered orders.
4. **Business scope:** Use delivered orders only for business metrics. Use all 16 weeks only where the question explicitly asks for the full dataset; otherwise filter to orders since 2026-09-28 00:00 IST.
5. **Night cost:** Night store cost is ₹2,300 per Night-enabled store per store-night. The audit covers 16 stores × 56 nights = 896 store-night slots, totaling ₹20,60,800. Day orders receive zero Night store cost.
6. **Contribution margin:** Revenue follows the case cost-sheet rule: gross margin rate × (GMV − discount) + delivery fee, adjusted for linked refunds, less rider cost, packaging, and applicable Night store cost.
7. **Experiment interpretation:** Keep all assigned users in the denominator. Report order lift alongside contribution economics and be transparent that random assignment was not documented in the README.

## Final takeaway

Night Owl has meaningful demand and stronger on-time performance than Day, but the current Night unit economics are negative: **−₹24.36 contribution margin per order**. The free-delivery test increased Night orders per assigned user by **14.85%**, while reducing contribution margin per assigned user relative to Control. The recommendation is to improve Night basket economics and test targeted incentives before scaling blanket free delivery.
