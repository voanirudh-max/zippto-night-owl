
import pandas as pd
import json
from pathlib import Path

RAW = Path("data/raw")
OUT = Path("data/processed")
REPORTS = Path("reports/cleaning")

OUT.mkdir(parents=True, exist_ok=True)
REPORTS.mkdir(parents=True, exist_ok=True)

# 1. Load raw orders
df = pd.read_csv(RAW / "orders.csv", dtype={"order_id": str})

initial_rows = len(df)

# 2. Normalize city names
city_map = {
    "blr": "Bengaluru",
    "bangalore": "Bengaluru",
    "bengaluru": "Bengaluru",
    "mum": "Mumbai",
    "bombay": "Mumbai",
    "mumbai": "Mumbai",
    "hyd": "Hyderabad",
    "hyderabad": "Hyderabad",
    "ggn": "Gurugram",
    "gurgaon": "Gurugram",
    "gurugram": "Gurugram",
}

df["city"] = (
    df["city"].astype("string").str.strip().str.lower().map(city_map)
)

if df["city"].isna().any():
    raise ValueError("Unmapped city values found. Inspect before cleaning.")

# 3. Normalize timestamps using source_system
app_mask = df["source_system"].eq("app")
pos_mask = df["source_system"].eq("legacy_pos")

app_time = (
    pd.to_datetime(df.loc[app_mask, "created_at"], errors="coerce")
    .dt.tz_localize("Asia/Kolkata")
)

pos_time = (
    pd.to_datetime(df.loc[pos_mask, "created_at"], errors="coerce", utc=True)
    .dt.tz_convert("Asia/Kolkata")
)

df["created_at_ist"] = pd.Series(
    pd.NaT, index=df.index, dtype="datetime64[ns, Asia/Kolkata]"
)

df.loc[app_mask, "created_at_ist"] = app_time
df.loc[pos_mask, "created_at_ist"] = pos_time

if df["created_at_ist"].isna().any():
    raise ValueError("Timestamp conversion failed for some rows.")

# 4. Separate refunds from normal order records
refunds = df[df["status"].eq("REFUNDED")].copy()
orders = df[~df["status"].eq("REFUNDED")].copy()

refunds["parent_order_id"] = refunds["order_id"].str.replace(
    r"-R$", "", regex=True
)

# Validate repeated refund IDs before removing duplicates
refund_fields = [
    col for col in refunds.columns
    if col not in ["source_system", "created_at", "created_at_ist"]
]

refund_checks = refunds.groupby("order_id")[refund_fields].nunique(
    dropna=False
)

if refund_checks.gt(1).any(axis=1).any():
    raise ValueError("Conflicting duplicate refund records found.")

# Prefer app representation when duplicate records exist across sources
refunds = refunds.sort_values(
    by="source_system",
    key=lambda s: s.map({"app": 0, "legacy_pos": 1})
)

refunds = refunds.drop_duplicates("order_id", keep="first")

# 5. Separate test orders
test_mask = (
    orders["is_test"].astype("string").str.lower().isin(["true", "1", "yes"])
)
test_orders = orders[test_mask].copy()
orders = orders[~test_mask].copy()


# 6. Investigate and validate duplicate order IDs

duplicate_rows = orders[
    orders.duplicated("order_id", keep=False)
].copy()

# Check every duplicate group after city and timestamp normalization.
# Ignore source_system because app and POS are different representations.
fields_to_check = [
    col for col in orders.columns
    if col not in ["order_id", "source_system", "created_at"]
]

duplicate_groups = orders[
    orders["order_id"].isin(duplicate_rows["order_id"])
]

mismatches = (
    duplicate_groups.groupby("order_id")[fields_to_check]
    .nunique(dropna=False)
)

conflicting_ids = mismatches.index[
    mismatches.gt(1).any(axis=1)
]

if len(conflicting_ids) > 0:
    raise ValueError(
        f"{len(conflicting_ids)} duplicate order IDs still have "
        "conflicting business fields. Investigate before deduplication."
    )

# Count IDs represented in both app and legacy POS.
source_counts = orders.groupby("order_id")["source_system"].nunique()
cross_source_ids = source_counts[source_counts > 1].index

# Retain app records when both sources represent the same order.
orders = orders.sort_values(
    by="source_system",
    key=lambda s: s.map({"app": 0, "legacy_pos": 1})
)

# All duplicate groups have now passed the consistency check.
orders = orders.drop_duplicates("order_id", keep="first")


# 7. Save duplicate and refund audit files
duplicate_rows.to_csv(
    REPORTS / "duplicate_order_rows.csv", index=False
)

test_orders.to_csv(
    REPORTS / "excluded_test_orders.csv", index=False
)

refunds.to_csv(
    OUT / "refund_transactions.csv", index=False
)
# Validate refund-to-order linkage
parent_ids = set(orders["order_id"])

refunds["parent_order_found"] = (
    refunds["parent_order_id"].isin(parent_ids)
)
print("\nREFUND AMOUNT AUDIT")
print("Refund columns:", refunds.columns.tolist())

for col in ["gmv", "discount", "delivery_fee"]:
    if col in refunds.columns:
        print(f"{col} total:", pd.to_numeric(
            refunds[col], errors="coerce"
        ).sum())
refund_gmv = pd.to_numeric(refunds["gmv"], errors="coerce")

print("\nREFUND SIGN CHECK")
print("Negative:", (refund_gmv < 0).sum())
print("Positive:", (refund_gmv > 0).sum())
print("Zero:", (refund_gmv == 0).sum())
print("Missing:", refund_gmv.isna().sum())
print("\nREFUND LINKAGE AUDIT")
print("Total refunds:", len(refunds))
print("Matched refunds:", refunds["parent_order_found"].sum())
print("Unmatched refunds:", (~refunds["parent_order_found"]).sum())
# 8. Validate one row per order
if orders["order_id"].duplicated().any():
    raise ValueError("Duplicate order IDs remain after deduplication.")

# 9. Save canonical order dataset
orders.to_csv(OUT / "canonical_orders.csv", index=False)

# 10. Save cleaning summary
summary = {
    "raw_rows": int(initial_rows),
    "refund_rows": int(len(refunds)),
    "test_order_rows": int(len(test_orders)),
    "duplicate_rows_in_non_refund_orders": int(len(duplicate_rows)),
    "cross_source_order_ids": int(len(cross_source_ids)),
    "canonical_order_rows": int(len(orders)),
    "unique_canonical_order_ids": int(orders["order_id"].nunique()),
}

with open(REPORTS / "cleaning_summary.json", "w") as f:
    json.dump(summary, f, indent=4)

print(json.dumps(summary, indent=4))
print("\nCleaning pipeline completed.")
