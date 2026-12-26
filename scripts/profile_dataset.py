"""
Zippto Night Owl — Phase 1 Data Quality Audit
Purpose: profile raw inputs without modifying them.
Run from the project root:
    python scripts/profile_dataset.py --data-dir data/raw --output-dir reports/audit

This script does NOT clean or overwrite source files. It produces an audit report,
a JSON summary, and a city-variant inventory for review.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import pandas as pd


REQUIRED_FILES = [
    "orders.csv",
    "customers.csv",
    "experiment_assignment.csv",
    "riders.csv",
    "stores.csv",
    "cost_rider_by_hour.csv",
    "cost_sheet.json",
]

REQUIRED_COLUMNS = {
    "orders.csv": {
        "order_id", "customer_id", "store_id", "rider_id", "city",
        "created_at", "source_system", "status", "gmv", "discount",
        "delivery_fee", "promo_code", "promised_minutes",
        "delivered_minutes", "is_test",
    },
    "customers.csv": {"customer_id", "city", "signup_date"},
    "experiment_assignment.csv": {"customer_id", "experiment_group", "assigned_at"},
    "riders.csv": {"rider_id", "city"},
    "stores.csv": {"store_id", "city", "night_enabled"},
    "cost_rider_by_hour.csv": {"hour", "rider_cost_per_order"},
}

CITY_MAP = {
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


def require_columns(name: str, frame: pd.DataFrame) -> None:
    missing = REQUIRED_COLUMNS[name] - set(frame.columns)
    if missing:
        raise AssertionError(f"{name}: missing required columns: {sorted(missing)}")


def duplicate_profile(frame: pd.DataFrame, key: str) -> dict[str, int]:
    duplicated_mask = frame.duplicated(key, keep="first")
    duplicate_groups = frame.loc[frame.duplicated(key, keep=False), key].nunique()
    return {
        "rows": int(len(frame)),
        "unique_keys": int(frame[key].nunique(dropna=True)),
        "duplicate_rows_beyond_first": int(duplicated_mask.sum()),
        "duplicate_key_groups": int(duplicate_groups),
        "null_key_rows": int(frame[key].isna().sum()),
    }


def city_key(value: Any) -> str:
    if pd.isna(value):
        return ""
    return str(value).strip().lower()


def canonical_city(value: Any) -> str:
    key = city_key(value)
    return CITY_MAP.get(key, f"UNMAPPED::{key}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", default="data/raw")
    parser.add_argument("--output-dir", default="reports/audit")
    args = parser.parse_args()

    data_dir = Path(args.data_dir)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    missing_files = [name for name in REQUIRED_FILES if not (data_dir / name).exists()]
    if missing_files:
        raise FileNotFoundError(
            f"Missing input files in {data_dir}: {missing_files}. "
            "Keep the original competition files together in data/raw."
        )

    frames: dict[str, pd.DataFrame] = {}
    for name in REQUIRED_COLUMNS:
        frames[name] = pd.read_csv(data_dir / name)
        require_columns(name, frames[name])

    orders = frames["orders.csv"].copy()
    customers = frames["customers.csv"].copy()
    assignments = frames["experiment_assignment.csv"].copy()
    riders = frames["riders.csv"].copy()
    stores = frames["stores.csv"].copy()
    rider_costs = frames["cost_rider_by_hour.csv"].copy()

    with open(data_dir / "cost_sheet.json", encoding="utf-8") as file:
        cost_sheet = json.load(file)

    # Fail loudly if dimension keys are not unique; a join could multiply orders.
    dimension_key_checks = {
        "customers.customer_id": customers["customer_id"],
        "assignments.customer_id": assignments["customer_id"],
        "riders.rider_id": riders["rider_id"],
        "stores.store_id": stores["store_id"],
    }
    for label, key_series in dimension_key_checks.items():
        if key_series.isna().any() or key_series.duplicated().any():
            raise AssertionError(
                f"{label} is not a unique, non-null key. Resolve this before joining."
            )

    if rider_costs["hour"].duplicated().any():
        raise AssertionError("cost_rider_by_hour.csv has duplicate hour keys.")
    expected_hours = set(range(24))
    actual_hours = set(pd.to_numeric(rider_costs["hour"], errors="coerce").dropna().astype(int))
    if actual_hours != expected_hours:
        raise AssertionError(
            f"Rider cost hours must cover 0..23 exactly. Found: {sorted(actual_hours)}"
        )

    # Timestamp parsing is diagnostic only. Do not localize/convert the source column.
    raw_ts = orders["created_at"].astype("string").str.strip()
    utc_z_suffix_mask = raw_ts.str.endswith("Z", na=False)
    app_mask = orders["source_system"] == "app"
    legacy_mask = orders["source_system"] == "legacy_pos"

    parsed_ts = pd.Series(pd.NaT, index=orders.index, dtype="datetime64[ns, Asia/Kolkata]")

    parsed_ts.loc[app_mask] = (
        pd.to_datetime(orders.loc[app_mask, "created_at"], format="mixed", errors="coerce")
        .dt.tz_localize("Asia/Kolkata")
    )

    parsed_ts.loc[legacy_mask] = (
        pd.to_datetime(orders.loc[legacy_mask, "created_at"], format="mixed", errors="coerce", utc=True)
        .dt.tz_convert("Asia/Kolkata")
    )
    # Refund convention is diagnosed, not silently assumed as final business logic.
    refund_mask = orders["status"].astype("string").str.upper().eq("REFUNDED")
    refund_rows = orders.loc[refund_mask].copy()
    refund_rows["candidate_original_order_id"] = (
    refund_rows["order_id"].astype("string").str.replace(r"-R$", "", regex=True)
    )
    original_ids = set(orders.loc[~refund_mask, "order_id"].dropna().astype(str))
    refund_rows["candidate_parent_exists"] = (
        refund_rows["candidate_original_order_id"].astype(str).isin(original_ids)
    )
    

    # Join coverage checks: counts are computed before any merge to avoid fan-out.
    order_customer_ids = set(orders["customer_id"].dropna().astype(str))
    order_store_ids = set(orders["store_id"].dropna().astype(str))
    order_rider_ids = set(orders["rider_id"].dropna().astype(str))
    customer_ids = set(customers["customer_id"].dropna().astype(str))
    store_ids = set(stores["store_id"].dropna().astype(str))
    rider_ids = set(riders["rider_id"].dropna().astype(str))
    assignment_ids = set(assignments["customer_id"].dropna().astype(str))

    city_values = pd.concat(
        [
            orders[["city"]].assign(source_file="orders.csv"),
            customers[["city"]].assign(source_file="customers.csv"),
            stores[["city"]].assign(source_file="stores.csv"),
            riders[["city"]].assign(source_file="riders.csv"),
        ],
        ignore_index=True,
    )
    city_values["raw_city"] = city_values["city"].astype("string")
    city_values["canonical_city_candidate"] = city_values["city"].map(canonical_city)
    city_values["normalised_key"] = city_values["city"].map(city_key)
    city_variants = (
        city_values.groupby(
            ["source_file", "raw_city", "canonical_city_candidate"],
            dropna=False,
        )
        .size()
        .reset_index(name="row_count")
        .sort_values(["source_file", "canonical_city_candidate", "raw_city"])
    )
    city_variants.to_csv(output_dir / "city_variants.csv", index=False)

    status_counts = orders["status"].astype("string").str.upper().value_counts(dropna=False)
    test_mask = orders["is_test"].fillna(False).astype(bool)
    duplicate_mask = orders.duplicated("order_id", keep="first")

    summary = {
        "input_files": {
            name: {
                "rows": int(len(frame)),
                "columns": list(frame.columns),
                "missing_cells": int(frame.isna().sum().sum()),
            }
            for name, frame in frames.items()
        },
        "orders": {
            "raw_rows": int(len(orders)),
            "order_id_profile": duplicate_profile(orders, "order_id"),
            "test_rows": int(test_mask.sum()),
            "status_counts": {str(k): int(v) for k, v in status_counts.items()},
            "delivered_rows_before_dedup": int(
                orders["status"].astype("string").str.upper().eq("DELIVERED").sum()
            ),
            "delivered_rows_after_dedup_only": int(
                (
                    orders["status"].astype("string").str.upper().eq("DELIVERED")
                    & ~duplicate_mask
                ).sum()
            ),
            "utc_z_suffix_rows": int(utc_z_suffix_mask.sum()),
            "timestamp_parse_failures": int(parsed_ts.isna().sum()),
            "source_system_counts": {
                str(k): int(v)
                for k, v in orders["source_system"].value_counts(dropna=False).items()
            },
            "missing_by_column": {
                str(k): int(v) for k, v in orders.isna().sum().items()
            },
            "negative_gmv_rows": int((orders["gmv"] < 0).sum()),
            "refund_rows": int(refund_mask.sum()),
            "refund_duplicate_rows_beyond_first": int(
                refund_rows.duplicated("order_id", keep="first").sum()
            ),
            "refund_candidate_parent_missing_rows": int(
                (~refund_rows["candidate_parent_exists"]).sum()
            ),
            "refund_suffix_rows": int(
                refund_rows["order_id"].astype("string").str.endswith("-R", na=False).sum()
            ),
            "test_rows_overlapping_duplicate_rows": int((test_mask & duplicate_mask).sum()),
        },
        "join_coverage": {
            "order_customer_ids_missing_from_customers": len(order_customer_ids - customer_ids),
            "order_store_ids_missing_from_stores": len(order_store_ids - store_ids),
            "order_rider_ids_missing_from_riders": len(order_rider_ids - rider_ids),
            "order_customer_ids_missing_from_assignments": len(
                order_customer_ids - assignment_ids
            ),
            "orders_with_null_customer_id": int(orders["customer_id"].isna().sum()),
            "orders_with_null_store_id": int(orders["store_id"].isna().sum()),
            "orders_with_null_rider_id": int(orders["rider_id"].isna().sum()),
        },
        "dimension_key_profiles": {
            "customers": duplicate_profile(customers, "customer_id"),
            "experiment_assignment": duplicate_profile(assignments, "customer_id"),
            "stores": duplicate_profile(stores, "store_id"),
            "riders": duplicate_profile(riders, "rider_id"),
        },
        "city_audit": {
            "raw_distinct_city_values": int(city_values["raw_city"].nunique(dropna=True)),
            "unmapped_city_variant_rows": int(
                city_values["canonical_city_candidate"].str.startswith("UNMAPPED::").sum()
            ),
            "variant_file": "city_variants.csv",
        },
        "cost_audit": {
            "rider_cost_hours": sorted(int(x) for x in rider_costs["hour"].tolist()),
            "cost_sheet": cost_sheet,
        },
        "notes": [
            "No raw input file was modified.",
            "UTC Z-suffix count is a raw-format diagnostic; confirm source_system semantics before conversion.",
            "Refund parent matching uses the candidate -R suffix rule only for profiling.",
            "Duplicate counts are based on repeated order_id, not full-row equality.",
            "City mapping is a diagnostic candidate; review city_variants.csv before applying it.",
        ],
    }

    with open(output_dir / "audit_summary.json", "w", encoding="utf-8") as file:
        json.dump(summary, file, indent=2, ensure_ascii=False)

    lines = [
        "# Zippto Night Owl — Phase 1 Data Quality Audit",
        "",
        "> Generated from raw files. No source data was modified.",
        "",
        "## File inventory",
        "",
        "| File | Rows | Columns | Missing cells |",
        "|---|---:|---:|---:|",
    ]
    for name, info in summary["input_files"].items():
        lines.append(
            f"| `{name}` | {info['rows']:,} | {len(info['columns'])} | "
            f"{info['missing_cells']:,} |"
        )
    lines += [
        "",
        "## Order-level checks",
        "",
        f"- Raw order rows: **{len(orders):,}**",
        f"- Duplicate rows beyond first by `order_id`: **{summary['orders']['order_id_profile']['duplicate_rows_beyond_first']:,}**",
        f"- Duplicate `order_id` groups: **{summary['orders']['order_id_profile']['duplicate_key_groups']:,}**",
        f"- Test rows: **{summary['orders']['test_rows']:,}**",
        f"- Raw timestamps ending in Z: **{summary['orders']['utc_z_suffix_rows']:,}**",
        f"- Timestamp parse failures: **{summary['orders']['timestamp_parse_failures']:,}**",
        f"- Refund rows: **{summary['orders']['refund_rows']:,}**",
        f"- Refund rows with no candidate parent: **{summary['orders']['refund_candidate_parent_missing_rows']:,}**",
        "",
        "## Join coverage",
        "",
    ]
    for key, value in summary["join_coverage"].items():
        lines.append(f"- {key}: **{value:,}**")
    lines += [
        "",
        "## Review before cleaning",
        "",
        "1. Confirm duplicate `order_id` rows are true duplicate events, not legitimate order updates.",
        "2. Confirm `source_system` defines timestamp timezone; do not infer timezone solely from a suffix.",
        "3. Confirm refund `-R` linking and whether multiple/partial refunds are possible.",
        "4. Review `city_variants.csv` before applying canonical city replacements.",
        "5. Confirm the intended treatment of test orders and non-delivered rows for each metric.",
        "",
        "## Reproducibility",
        "",
        "Re-run the command shown in the script header. The JSON summary and city variant CSV are generated outputs.",
    ]
    (output_dir / "data_audit_report.md").write_text("\n".join(lines), encoding="utf-8")

    print(f"Audit complete. Outputs written to: {output_dir}")
    print(f"Raw order rows: {len(orders):,}")
    print(
        "Duplicate rows beyond first: "
        f"{summary['orders']['order_id_profile']['duplicate_rows_beyond_first']:,}"
    )
    print(f"Test rows: {summary['orders']['test_rows']:,}")
    print(f"UTC Z-suffix rows: {summary['orders']['utc_z_suffix_rows']:,}")
    print(f"Refund rows: {summary['orders']['refund_rows']:,}")


if __name__ == "__main__":
    main()
