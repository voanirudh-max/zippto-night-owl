


import pandas as pd
from pathlib import Path

# 1. File locations
DATA = Path("data/processed")
REPORTS = Path("reports/cleaning")
REPORTS.mkdir(parents=True, exist_ok=True)

# 2. Load canonical orders
df = pd.read_csv(DATA / "canonical_orders.csv")

# 3. Parse timestamps and verify IST
df["created_at_ist"] = pd.to_datetime(
    df["created_at_ist"],
    errors="coerce"
)

assert df["created_at_ist"].notna().all(), "Missing timestamps"

# 4. Keep only delivered orders
delivered = df[
    df["status"].str.upper().eq("DELIVERED")
].copy()

assert delivered["order_id"].is_unique

# 5. Extract hour and business date
delivered["hour"] = delivered["created_at_ist"].dt.hour
delivered["business_date"] = (
    delivered["created_at_ist"].dt.date
)

# 6. Classify Day and Night
delivered["period"] = "Day"

delivered.loc[
    delivered["hour"].between(0, 3),
    "period"
] = "Night"

# 7. Apply exact launch cutoff
launch_cutoff = pd.Timestamp(
    "2026-09-28 00:00:00",
    tz="Asia/Kolkata"
)

delivered["since_launch"] = (
    delivered["created_at_ist"] >= launch_cutoff
)

# 8. Save analytical dataset
delivered.to_csv(
    DATA / "delivered_orders.csv",
    index=False
)

# 9. Validation summary
print("Delivered orders:", len(delivered))
print("Unique order IDs:", delivered["order_id"].nunique())

print("\nDay/Night split:")
print(delivered["period"].value_counts())

print("\nSince launch:")
print(delivered["since_launch"].value_counts())

print("\nNight orders since launch:")
print(
    len(delivered[
        delivered["since_launch"] &
        delivered["period"].eq("Night")
    ])
)

print("\nSaved: data/processed/delivered_orders.csv")
