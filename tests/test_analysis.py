"""Unit tests for src/analysis.py and src/insights.py."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from src.analysis import (
    analyze_categories,
    analyze_daily_sales,
    analyze_monthly_sales,
    analyze_products,
    analyze_regions,
    analyze_weekly_sales,
    get_top_products,
    load_cleaned_data,
    run_full_analysis,
)
from src.insights import generate_business_insights
from src.kpi import calculate_kpis


def test_analysis_tables_reconcile_with_total_revenue(sample_cleaned_df: pd.DataFrame) -> None:
    kpis = calculate_kpis(sample_cleaned_df)
    daily = analyze_daily_sales(sample_cleaned_df)
    weekly = analyze_weekly_sales(sample_cleaned_df)
    monthly = analyze_monthly_sales(sample_cleaned_df)
    products = analyze_products(sample_cleaned_df)
    categories = analyze_categories(sample_cleaned_df)
    regions = analyze_regions(sample_cleaned_df)

    assert round(daily["total_revenue"].sum(), 2) == kpis["total_revenue"]
    assert round(weekly["total_revenue"].sum(), 2) == kpis["total_revenue"]
    assert round(monthly["total_revenue"].sum(), 2) == kpis["total_revenue"]
    assert round(products["total_revenue"].sum(), 2) == kpis["total_revenue"]
    assert round(categories["total_revenue"].sum(), 2) == kpis["total_revenue"]
    assert round(regions["total_revenue"].sum(), 2) == kpis["total_revenue"]

    top_qty = get_top_products(products, by="quantity_sold", n=1)
    assert top_qty.iloc[0]["product_name"] == "Monitor"
    assert int(top_qty.iloc[0]["quantity_sold"]) == 3


def test_weekly_gap_does_not_misalign_wow(sample_cleaned_df: pd.DataFrame) -> None:
    # Add an order two weeks later (skipping 2026-11-30..2026-12-06)
    gap_row = sample_cleaned_df.iloc[[0]].copy()
    gap_row["order_id"] = "ORD-199"
    gap_row["order_date"] = pd.Timestamp("2026-12-08")
    gapped_df = pd.concat([sample_cleaned_df, gap_row], ignore_index=True)

    weekly = analyze_weekly_sales(gapped_df)
    last_row = weekly.iloc[-1]
    assert last_row["week_start"].strftime("%Y-%m-%d") == "2026-12-07"
    assert pd.isna(last_row["prev_week_revenue"])
    assert pd.isna(last_row["wow_revenue_growth_pct"])


def test_insights_and_run_full_analysis(
    tmp_path: Path, sample_cleaned_df: pd.DataFrame
) -> None:
    cleaned_csv = tmp_path / "sales_cleaned.csv"
    export_df = sample_cleaned_df.copy()
    export_df["order_date"] = export_df["order_date"].dt.strftime("%Y-%m-%d")
    export_df.to_csv(cleaned_csv, index=False)

    out_dir = tmp_path / "processed"
    results = run_full_analysis(cleaned_path=cleaned_csv, output_dir=out_dir)

    assert (out_dir / "kpi_summary.json").exists()
    assert (out_dir / "weekly_analysis.csv").exists()
    assert (out_dir / "product_analysis.csv").exists()
    assert (out_dir / "region_analysis.csv").exists()

    payload = json.loads((out_dir / "kpi_summary.json").read_text(encoding="utf-8"))
    assert payload["total_revenue"] == 500.0
    assert len(results["insights"]) >= 4

    # Empty dataset insight check
    empty_insights = generate_business_insights({"gross_orders": 0, "total_orders": 0})
    assert "No order records match" in empty_insights[0]


def test_load_cleaned_data_missing_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="Cleaned dataset not found"):
        load_cleaned_data(tmp_path / "missing_cleaned.csv")
