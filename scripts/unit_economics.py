
import json
import pandas as pd
from pathlib import Path

# --------------------------------------------------
# 1. FILE LOCATIONS AND INPUTS
# --------------------------------------------------

RAW = Path("data/raw")
DATA = Path("data/processed")
REPORTS = Path("reports/unit_economics")

REPORTS.mkdir(parents=True, exist_ok=True)

orders = pd.read_csv(DATA / "delivered_orders.csv")
refunds = pd.read_csv(DATA / "refund_transactions.csv")
rider_costs = pd.read_csv(RAW / "cost_rider_by_hour.csv")
stores = pd.read_csv(RAW / "stores.csv")

with open(RAW / "cost_sheet.json") as f:
    costs = json.load(f)

# --------------------------------------------------
# 2. VALIDATE INPUTS
# --------------------------------------------------

required_order_columns = {
    "order_id", "store_id", "created_at_ist",
    "gmv", "discount", "delivery_fee",
    "hour", "business_date", "period", "since_launch"
}

assert required_order_columns.issubset(orders.columns)
assert {"order_id", "parent_order_id", "gmv"}.issubset(refunds.columns)
assert {"hour", "rider_cost_per_order"}.issubset(rider_costs.columns)
assert {"store_id", "night_enabled"}.issubset(stores.columns)

assert orders["order_id"].is_unique
assert stores["store_id"].is_unique

rider_costs["hour"] = pd.to_numeric(
    rider_costs["hour"], errors="raise"
)

assert set(rider_costs["hour"]) == set(range(24))
assert rider_costs["hour"].is_unique

# --------------------------------------------------
# 3. KEEP POST-LAUNCH DELIVERED ORDERS
# --------------------------------------------------

orders["since_launch"] = (
    orders["since_launch"].astype(str).str.lower().eq("true")
)

orders = orders[orders["since_launch"]].copy()

orders["business_date"] = pd.to_datetime(
    orders["business_date"]
).dt.date

orders["hour"] = pd.to_numeric(
    orders["hour"], errors="raise"
)

orders["period"] = orders["period"].astype(str)

assert orders["period"].isin(["Day", "Night"]).all()

# --------------------------------------------------
# 4. CALCULATE ORDER REVENUE
# --------------------------------------------------

gross_margin = float(costs["gross_margin_on_goods"])
packaging_cost = float(costs["packaging_cost_per_order"])
night_store_cost = float(costs["night_store_cost_per_store_per_night_inr"])

for col in ["gmv", "discount", "delivery_fee"]:
    orders[col] = pd.to_numeric(orders[col], errors="raise")

# Revenue from goods after discount, plus delivery fee.
orders["order_net_revenue"] = (
    gross_margin * (orders["gmv"] - orders["discount"])
    + orders["delivery_fee"]
)

# --------------------------------------------------
# 5. RECONCILE REFUNDS TO DELIVERED ORDERS
# --------------------------------------------------

refunds["gmv"] = pd.to_numeric(refunds["gmv"], errors="raise")
refunds["discount"] = pd.to_numeric(
    refunds["discount"], errors="raise"
)
refunds["delivery_fee"] = pd.to_numeric(
    refunds["delivery_fee"], errors="raise"
)

refunds["refund_net_revenue"] = (
    gross_margin * (refunds["gmv"] - refunds["discount"])
    + refunds["delivery_fee"]
)

# A refund may have a separate transaction ID.
# parent_order_id identifies the original order.
delivered_ids = set(orders["order_id"])

refunds["parent_is_delivered"] = (
    refunds["parent_order_id"].isin(delivered_ids)
)

refunds_for_delivered = refunds[
    refunds["parent_is_delivered"]
].copy()

refund_by_order = (
    refunds_for_delivered
    .groupby("parent_order_id")["refund_net_revenue"]
    .sum()
)

orders["refund_net_revenue"] = (
    orders["order_id"].map(refund_by_order).fillna(0)
)

# Refund amounts are negative, so adding them reduces revenue.
orders["net_revenue_after_refunds"] = (
    orders["order_net_revenue"]
    + orders["refund_net_revenue"]
)

# --------------------------------------------------
# 6. ADD RIDER COST BY ORDER HOUR
# --------------------------------------------------

orders = orders.merge(
    rider_costs,
    on="hour",
    how="left",
    validate="many_to_one"
)

assert orders["rider_cost_per_order"].notna().all()

orders["rider_cost"] = orders["rider_cost_per_order"]

# --------------------------------------------------
# 7. ADD PACKAGING COST
# --------------------------------------------------

orders["packaging_cost"] = packaging_cost

# --------------------------------------------------
# 8. IDENTIFY NIGHT-ENABLED STORES
# --------------------------------------------------

stores["night_enabled"] = (
    stores["night_enabled"]
    .astype(str).str.lower().isin(["true", "1", "yes"])
)

night_stores = stores[
    stores["night_enabled"]
][["store_id"]].copy()

# --------------------------------------------------
# 9. BUILD COMPLETE STORE-NIGHT GRID
# --------------------------------------------------

launch_date = pd.Timestamp("2026-09-28").date()
last_date = max(orders["business_date"])

all_dates = pd.date_range(
    start=launch_date,
    end=last_date,
    freq="D"
).date

# Every night-enabled store gets a cost on every
# calendar night in the post-launch observation period.
store_nights = (
    night_stores.assign(_key=1)
    .merge(
        pd.DataFrame({"business_date": all_dates, "_key": 1}),
        on="_key"
    )
    .drop(columns="_key")
)

# Count night orders for each store and date.
night_orders = orders[
    orders["period"].eq("Night")
][["store_id", "business_date", "order_id"]]

night_counts = (
    night_orders
    .groupby(["store_id", "business_date"])
    .size()
    .rename("night_order_count")
    .reset_index()
)

store_nights = store_nights.merge(
    night_counts,
    on=["store_id", "business_date"],
    how="left",
    validate="one_to_one"
)

store_nights["night_order_count"] = (
    store_nights["night_order_count"].fillna(0).astype(int)
)

store_nights["night_store_cost"] = night_store_cost

# Allocate a store-night cost across that store's
# night orders when orders exist.
store_nights["store_cost_per_order"] = 0.0

has_orders = store_nights["night_order_count"] > 0

store_nights.loc[has_orders, "store_cost_per_order"] = (
    store_nights.loc[has_orders, "night_store_cost"]
    / store_nights.loc[has_orders, "night_order_count"]
)

# Zero-order store-nights remain in this audit table.
# Their cost is included in total contribution margin.
store_nights["unallocated_zero_order_cost"] = 0.0

store_nights.loc[~has_orders, "unallocated_zero_order_cost"] = (
    night_store_cost
)

# --------------------------------------------------
# 10. ALLOCATE NIGHT STORE COST TO NIGHT ORDERS
# --------------------------------------------------

orders = orders.merge(
    store_nights[
        ["store_id", "business_date", "store_cost_per_order"]
    ],
    on=["store_id", "business_date"],
    how="left",
    validate="many_to_one"
)

# Night store costs apply ONLY to Night orders.
orders["night_store_cost_per_order"] = (
    orders["store_cost_per_order"].fillna(0)
)

orders.loc[
    orders["period"] == "Day",
    "night_store_cost_per_order"
] = 0
# --------------------------------------------------
# 11. CALCULATE CONTRIBUTION MARGIN
# --------------------------------------------------

orders["contribution_margin"] = (
    orders["net_revenue_after_refunds"]
    - orders["rider_cost"]
    - orders["packaging_cost"]
    - orders["night_store_cost_per_order"]
)

# --------------------------------------------------
# 12. BUILD DAY/NIGHT PROFITABILITY SUMMARY
# --------------------------------------------------

summary = (
    orders.groupby("period")
    .agg(
        orders=("order_id", "nunique"),
        gmv=("gmv", "sum"),
        discounts=("discount", "sum"),
        order_net_revenue=("order_net_revenue", "sum"),
        refund_impact=("refund_net_revenue", "sum"),
        net_revenue=("net_revenue_after_refunds", "sum"),
        rider_cost=("rider_cost", "sum"),
        packaging_cost=("packaging_cost", "sum"),
        allocated_night_store_cost=(
            "night_store_cost_per_order", "sum"
        ),
        contribution_margin=("contribution_margin", "sum")
    )
)

# Zero-order store-night costs cannot be assigned to
# individual orders, but must be included in total cost.
zero_order_cost = store_nights[
    "unallocated_zero_order_cost"
].sum()

summary["zero_order_store_cost"] = 0.0

if "Night" in summary.index:
    summary.loc["Night", "zero_order_store_cost"] = zero_order_cost

summary["total_store_cost"] = (
    summary["allocated_night_store_cost"]
    + summary["zero_order_store_cost"]
)

summary["contribution_margin"] = (
    summary["net_revenue"]
    - summary["rider_cost"]
    - summary["packaging_cost"]
    - summary["total_store_cost"]
)

summary["contribution_margin_per_order"] = (
    summary["contribution_margin"] / summary["orders"]
)

summary["contribution_margin_percent"] = (
    summary["contribution_margin"]
    / summary["net_revenue"].replace(0, pd.NA)
) * 100

# --------------------------------------------------
# 13. SAVE OUTPUTS
# --------------------------------------------------

orders.to_csv(
    DATA / "unit_economics_orders.csv",
    index=False
)

store_nights.to_csv(
    REPORTS / "store_night_cost_audit.csv",
    index=False
)

summary.to_csv(
    REPORTS / "day_night_profitability.csv"
)

audit = {
    "post_launch_delivered_orders": int(len(orders)),
    "unique_orders": int(orders["order_id"].nunique()),
    "matched_refund_transactions": int(len(refunds_for_delivered)),
    "refund_transactions_not_linked_to_delivered_orders": int(
        (~refunds["parent_is_delivered"]).sum()
    ),
    "night_enabled_stores": int(len(night_stores)),
    "calendar_nights": int(len(all_dates)),
    "total_store_night_slots": int(len(store_nights)),
    "zero_order_store_nights": int(
        (store_nights["night_order_count"] == 0).sum()
    ),
    "total_night_store_cost": float(
        store_nights["night_store_cost"].sum()
    ),
    "zero_order_night_store_cost": float(zero_order_cost)
}

with open(REPORTS / "unit_economics_audit.json", "w") as f:
    json.dump(audit, f, indent=4)

print("\nUNIT ECONOMICS AUDIT")
print(json.dumps(audit, indent=4))

print("\nDAY/NIGHT PROFITABILITY")
print(summary.round(2).to_string())

print("\nSaved:")
print("data/processed/unit_economics_orders.csv")
print("reports/unit_economics/day_night_profitability.csv")
print("reports/unit_economics/store_night_cost_audit.csv")
print("reports/unit_economics/unit_economics_audit.json")
