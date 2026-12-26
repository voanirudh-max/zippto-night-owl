
import pandas as pd

df = pd.read_csv("data/processed/canonical_orders.csv")

df["created_at_ist"] = pd.to_datetime(df["created_at_ist"])

launch = pd.Timestamp("2026-09-28", tz="Asia/Kolkata")

df = df[
    (df["created_at_ist"] >= launch) &
    (df["status"].str.upper().str.strip() == "DELIVERED")
].copy()

for col in ["gmv", "discount", "delivery_fee"]:
    df[col] = pd.to_numeric(df[col], errors="coerce")

df["goods_gross_profit"] = 0.22 * (df["gmv"] - df["discount"])

df["gross_profit_before_operating_costs"] = (
    df["goods_gross_profit"] + df["delivery_fee"]
)

print(df[[
    "order_id",
    "goods_gross_profit",
    "gross_profit_before_operating_costs"
]].head())

print("Rows analysed:", len(df))

df["hour"] = df["created_at_ist"].dt.hour

df["period"] = df["hour"].apply(
    lambda h: "Night" if 0 <= h < 4 else "Day"
)

summary = df.groupby("period").agg(
    orders=("order_id", "nunique"),
    gmv=("gmv", "sum"),
    goods_gross_profit=("goods_gross_profit", "sum"),
    gross_profit=("gross_profit_before_operating_costs", "sum")
)

summary["gross_profit_per_order"] = (
    summary["gross_profit"] / summary["orders"]
)

print("\n=== DAY VS NIGHT PROFITABILITY ===")
print(summary.round(2))