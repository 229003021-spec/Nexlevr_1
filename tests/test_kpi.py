"""Unit tests for src/kpi.py."""

from __future__ import annotations

import pandas as pd

from src.kpi import add_time_dimensions, calculate_kpis, calculate_wow_growth


def test_monday_sunday_week_alignment(sample_cleaned_df: pd.DataFrame) -> None:
    enriched = add_time_dimensions(sample_cleaned_df)
    # 2026-11-16 is Monday; 2026-11-18 (Wed) must align to 2026-11-16..2026-11-22
    wed_row = enriched.loc[enriched["order_id"] == "ORD-102"].iloc[0]
    assert wed_row["week_start"].strftime("%Y-%m-%d") == "2026-11-16"
    assert wed_row["week_end"].strftime("%Y-%m-%d") == "2026-11-22"
    assert wed_row["week_label"] == "2026-11-16 to 2026-11-22"


def test_calculate_kpis_business_rules_and_wow(sample_cleaned_df: pd.DataFrame) -> None:
    kpis = calculate_kpis(sample_cleaned_df)

    # Completed orders only: ORD-101 ($150) + ORD-102 ($50) + ORD-103 ($300) = $500
    assert kpis["total_revenue"] == 500.0
    assert kpis["total_orders"] == 3
    assert kpis["gross_orders"] == 5
    assert kpis["cancelled_orders"] == 1
    assert kpis["returned_orders"] == 1
    assert kpis["total_quantity_sold"] == 5
    assert kpis["average_order_value"] == round(500.0 / 3, 2)
    assert kpis["total_customers"] == 2  # CUST-01, CUST-02 (excludes UNKNOWN & non-completed)

    # Latest week (2026-11-23): $300 vs Week 1 (2026-11-16): $200 -> +50.0%
    assert kpis["weekly_revenue"] == 300.0
    assert kpis["previous_week_revenue"] == 200.0
    assert kpis["wow_revenue_growth_pct"] == 50.0
    assert kpis["best_selling_product"]["product_name"] == "Monitor"
    assert kpis["best_performing_category"]["product_category"] == "Electronics"
    assert kpis["best_performing_region"]["region"] == "North"


def test_calculate_kpis_guards_duplicate_order_ids(sample_cleaned_df: pd.DataFrame) -> None:
    duplicated = pd.concat([sample_cleaned_df, sample_cleaned_df.iloc[[0]]], ignore_index=True)
    kpis = calculate_kpis(duplicated)
    assert kpis["total_orders"] == 3
    assert kpis["gross_orders"] == 5


def test_calculate_kpis_zero_revenue_when_only_cancelled_returned(
    sample_cleaned_df: pd.DataFrame,
) -> None:
    non_completed = sample_cleaned_df.loc[~sample_cleaned_df["is_revenue_valid"]].copy()
    kpis = calculate_kpis(non_completed)
    assert kpis["total_revenue"] == 0.0
    assert kpis["total_orders"] == 0
    assert kpis["gross_orders"] == 2
    assert kpis["average_order_value"] == 0.0


def test_wow_growth_handles_zero_and_missing_baseline() -> None:
    assert calculate_wow_growth(120.0, 100.0) == 20.0
    assert calculate_wow_growth(80.0, 100.0) == -20.0
    assert calculate_wow_growth(100.0, 0.0) is None
    assert calculate_wow_growth(100.0, None) is None
