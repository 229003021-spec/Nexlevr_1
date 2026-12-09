"""Unit tests for src/clean.py."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from src.clean import (
    clean_sales_data,
    save_and_verify_cleaned_data,
    validate_cleaned_data,
)


def test_clean_sales_data_handles_anomalies_and_preserves_cancelled_returned(
    sample_raw_df: pd.DataFrame,
) -> None:
    cleaned, audit = clean_sales_data(sample_raw_df)

    assert audit["raw_rows"] == 8
    assert audit["exact_duplicates_removed"] == 1
    assert audit["invalid_date_rows_dropped"] == 1
    assert audit["invalid_quantity_or_price_dropped"] == 2
    assert audit["missing_total_sales_recomputed"] == 1
    assert audit["mismatched_total_sales_corrected"] == 1
    assert audit["cleaned_rows"] == 4

    # Verify normalized categorical values and safe missing imputations
    ord1 = cleaned.loc[cleaned["order_id"] == "ORD-001"].iloc[0]
    assert ord1["product_category"] == "Electronics"
    assert ord1["region"] == "North"
    assert ord1["payment_method"] == "UPI"
    assert ord1["order_status"] == "Completed"
    assert bool(ord1["is_revenue_valid"]) is True
    assert ord1["net_revenue"] == 100.0

    ord2 = cleaned.loc[cleaned["order_id"] == "ORD-002"].iloc[0]
    assert ord2["order_date"].strftime("%Y-%m-%d") == "2026-11-24"
    assert ord2["customer_id"] == "UNKNOWN"
    assert ord2["region"] == "Unknown"
    assert ord2["payment_method"] == "Cash on Delivery"
    assert ord2["total_sales"] == 60.0

    # Cancelled & Returned orders retained with net_revenue == 0.0
    ord3 = cleaned.loc[cleaned["order_id"] == "ORD-003"].iloc[0]
    assert ord3["total_sales"] == 40.0
    assert bool(ord3["is_revenue_valid"]) is False
    assert ord3["net_revenue"] == 0.0

    ord4 = cleaned.loc[cleaned["order_id"] == "ORD-004"].iloc[0]
    assert ord4["payment_method"] == "Unknown"
    assert bool(ord4["is_revenue_valid"]) is False
    assert ord4["net_revenue"] == 0.0

    validate_cleaned_data(cleaned)


def test_clean_missing_required_column_raises_value_error(sample_raw_df: pd.DataFrame) -> None:
    incomplete = sample_raw_df.drop(columns=["order_id"])
    with pytest.raises(ValueError, match="missing required columns"):
        clean_sales_data(incomplete)


def test_validate_cleaned_data_catches_invalid_rows(sample_cleaned_df: pd.DataFrame) -> None:
    bad_qty = sample_cleaned_df.copy()
    bad_qty.loc[0, "quantity_sold"] = 0
    with pytest.raises(ValueError, match="quantity_sold"):
        validate_cleaned_data(bad_qty)

    bad_cancelled_rev = sample_cleaned_df.copy()
    bad_cancelled_rev.loc[bad_cancelled_rev["order_status"] == "Cancelled", "net_revenue"] = 50.0
    with pytest.raises(ValueError, match="Cancelled or Returned"):
        validate_cleaned_data(bad_cancelled_rev)

    empty_df = sample_cleaned_df.iloc[0:0].copy()
    with pytest.raises(ValueError, match="0 rows"):
        validate_cleaned_data(empty_df)


def test_save_and_verify_cleaned_data_roundtrip(
    tmp_path: Path, sample_raw_df: pd.DataFrame
) -> None:
    cleaned, _ = clean_sales_data(sample_raw_df)
    target = tmp_path / "processed" / "sales_cleaned.csv"

    saved = save_and_verify_cleaned_data(cleaned, output_path=target)
    assert saved.exists()
    reloaded = pd.read_csv(saved, parse_dates=["order_date"])
    assert len(reloaded) == len(cleaned)
