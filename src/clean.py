"""Data cleaning, validation, and export module for the Nexlevr_1 pipeline.

Transforms the raw sales DataFrame into a validated, analysis-ready dataset
while documenting every cleaning decision and preserving the raw source file.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any
import numpy as np
import pandas as pd

from src.inspect_data import parse_dates_safely


DEFAULT_CLEANED_DATA_PATH = (
    Path(__file__).resolve().parent.parent / "data" / "processed" / "sales_cleaned.csv"
)

REQUIRED_COLUMNS = [
    "order_id",
    "order_date",
    "customer_id",
    "product_name",
    "product_category",
    "quantity_sold",
    "unit_price",
    "total_sales",
    "region",
    "payment_method",
    "order_status",
]

ALLOWED_REGIONS = {"North", "South", "East", "West", "Unknown"}
ALLOWED_PAYMENT_METHODS = {
    "Credit Card",
    "Debit Card",
    "UPI",
    "Net Banking",
    "Cash on Delivery",
    "Unknown",
}
ALLOWED_ORDER_STATUSES = {"Completed", "Cancelled", "Returned"}

PAYMENT_METHOD_ALIASES = {
    "credit card": "Credit Card",
    "debit card": "Debit Card",
    "upi": "UPI",
    "net banking": "Net Banking",
    "netbanking": "Net Banking",
    "cash on delivery": "Cash on Delivery",
    "cod": "Cash on Delivery",
}

CATEGORY_ALIASES = {
    "electronics": "Electronics",
    "home & kitchen": "Home & Kitchen",
    "office supplies": "Office Supplies",
    "apparel & accessories": "Apparel & Accessories",
    "fitness & outdoors": "Fitness & Outdoors",
}


def _normalize_text(series: pd.Series) -> pd.Series:
    """Trim outer whitespace while keeping missing values as pd.NA."""
    normalized = series.astype("string").str.strip()
    return normalized.replace("", pd.NA)


def _normalize_categorical_fields(df: pd.DataFrame) -> pd.DataFrame:
    """Standardize whitespace, casing, and known aliases on text/categorical columns."""
    text_cols = [
        "order_id",
        "customer_id",
        "product_name",
        "product_category",
        "region",
        "payment_method",
        "order_status",
    ]
    for col in text_cols:
        df[col] = _normalize_text(df[col])

    # Impute non-critical missing attributes rather than discarding valid orders
    df["customer_id"] = df["customer_id"].fillna("UNKNOWN")
    df["region"] = df["region"].fillna("Unknown").str.title()
    df["payment_method"] = df["payment_method"].fillna("Unknown")

    # Map payment aliases (e.g., "cod" -> "Cash on Delivery", "upi" -> "UPI")
    pm_lower = df["payment_method"].str.lower()
    df["payment_method"] = pm_lower.map(PAYMENT_METHOD_ALIASES).fillna(
        df["payment_method"].where(df["payment_method"] == "Unknown", df["payment_method"].str.title())
    )

    # Map canonical product categories
    cat_lower = df["product_category"].str.lower()
    df["product_category"] = cat_lower.map(CATEGORY_ALIASES).fillna(df["product_category"].str.title())

    # Normalize order_status to Title Case (Completed / Cancelled / Returned)
    df["order_status"] = df["order_status"].str.title()

    return df


def clean_sales_data(raw_df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Clean raw sales records and return the cleaned DataFrame plus audit stats.

    Cleaning rules applied:
      1. Verify required raw columns exist.
      2. Drop exact duplicate rows (keeping first occurrence).
      3. Trim text fields, normalize categories, and impute non-critical missing values
         (customer_id -> "UNKNOWN", region/payment_method -> "Unknown").
      4. Parse order_date across supported formats and drop rows with invalid/missing dates.
      5. Coerce quantity_sold, unit_price, and total_sales to numeric types; drop rows
         with missing, non-integer, or non-positive quantity_sold or unit_price.
      6. Drop rows missing essential order identifiers/product/status or unrecognized status.
      7. Deduplicate any remaining conflicting duplicate order_id rows.
      8. Recompute missing or mismatched total_sales = round(quantity_sold * unit_price, 2).
      9. Retain Cancelled and Returned orders, adding is_revenue_valid and net_revenue.
    """
    missing_cols = [col for col in REQUIRED_COLUMNS if col not in raw_df.columns]
    if missing_cols:
        raise ValueError(f"Raw dataset is missing required columns: {missing_cols}")

    # Work on a copy so raw_df remains completely untouched in memory
    df = raw_df.copy()
    audit: dict[str, Any] = {"raw_rows": len(df)}

    # 1. Remove exact duplicate rows
    before = len(df)
    df = df.drop_duplicates(keep="first").reset_index(drop=True)
    audit["exact_duplicates_removed"] = before - len(df)

    # 2. Normalize categorical and text fields + safe imputations
    df = _normalize_categorical_fields(df)

    # 3. Parse order_date and drop invalid/missing dates (weekly reports require valid dates)
    df["order_date"] = parse_dates_safely(df["order_date"])
    before = len(df)
    df = df.dropna(subset=["order_date"]).copy()
    audit["invalid_date_rows_dropped"] = before - len(df)

    # 4. Drop rows missing essential keys or valid order_status
    before = len(df)
    essential_valid = (
        df["order_id"].notna()
        & df["product_name"].notna()
        & df["product_category"].notna()
        & df["order_status"].isin(ALLOWED_ORDER_STATUSES)
    )
    df = df.loc[essential_valid].copy()
    audit["invalid_essential_or_status_dropped"] = before - len(df)

    # 5. Coerce numerical columns and enforce sensible business rules
    df["quantity_sold"] = pd.to_numeric(df["quantity_sold"], errors="coerce")
    df["unit_price"] = pd.to_numeric(df["unit_price"], errors="coerce")
    df["total_sales"] = pd.to_numeric(df["total_sales"], errors="coerce")

    before = len(df)
    valid_qty = (
        df["quantity_sold"].notna()
        & (df["quantity_sold"] > 0)
        & np.isclose(df["quantity_sold"] % 1, 0)
    )
    valid_price = df["unit_price"].notna() & (df["unit_price"] > 0)
    df = df.loc[valid_qty & valid_price].copy()
    audit["invalid_quantity_or_price_dropped"] = before - len(df)

    df["quantity_sold"] = df["quantity_sold"].astype("int64")
    df["unit_price"] = df["unit_price"].round(2).astype("float64")

    # 6. Ensure no unintended duplicate order_id remains
    before = len(df)
    df = df.drop_duplicates(subset=["order_id"], keep="first").copy()
    audit["duplicate_order_id_dropped"] = before - len(df)

    # 7. Impute missing total_sales and reconcile mismatched totals
    expected_total = (df["quantity_sold"] * df["unit_price"]).round(2)
    missing_total_mask = df["total_sales"].isna()
    mismatch_mask = (~missing_total_mask) & ((df["total_sales"] - expected_total).abs() > 0.01)

    audit["missing_total_sales_recomputed"] = int(missing_total_mask.sum())
    audit["mismatched_total_sales_corrected"] = int(mismatch_mask.sum())

    df["total_sales"] = expected_total.astype("float64")

    # 8. Handle Cancelled and Returned orders explicitly without deleting them
    df["is_revenue_valid"] = df["order_status"] == "Completed"
    df["net_revenue"] = np.where(df["is_revenue_valid"], df["total_sales"], 0.0).round(2)

    # Sort chronologically by order_date and order_id for clean downstream processing
    df = df.sort_values(["order_date", "order_id"]).reset_index(drop=True)

    audit["cleaned_rows"] = len(df)
    audit["completed_orders"] = int((df["order_status"] == "Completed").sum())
    audit["cancelled_orders"] = int((df["order_status"] == "Cancelled").sum())
    audit["returned_orders"] = int((df["order_status"] == "Returned").sum())

    return df, audit


def validate_cleaned_data(df: pd.DataFrame) -> None:
    """Validate cleaned DataFrame against schema, data types, and business rules.

    Raises:
        ValueError: With a clear description of any failed validation check.
    """
    errors: list[str] = []

    expected_cols = REQUIRED_COLUMNS + ["is_revenue_valid", "net_revenue"]
    missing_cols = [col for col in expected_cols if col not in df.columns]
    if missing_cols:
        errors.append(f"Missing required cleaned columns: {missing_cols}")
        raise ValueError("Validation failed:\n- " + "\n- ".join(errors))

    if df.empty:
        errors.append("Cleaned dataset has 0 rows.")

    # Null check across all columns
    null_counts = df[expected_cols].isna().sum()
    cols_with_nulls = null_counts[null_counts > 0].to_dict()
    if cols_with_nulls:
        errors.append(f"Unexpected missing values found: {cols_with_nulls}")

    # Date validity check
    if not pd.api.types.is_datetime64_any_dtype(df["order_date"]):
        errors.append("Column 'order_date' is not a valid datetime dtype.")

    # Numeric validity and business rules
    if not pd.api.types.is_integer_dtype(df["quantity_sold"]) or (df["quantity_sold"] <= 0).any():
        errors.append("Column 'quantity_sold' must be positive integers (> 0).")

    if not pd.api.types.is_float_dtype(df["unit_price"]) or (df["unit_price"] <= 0).any():
        errors.append("Column 'unit_price' must be positive floats (> 0).")

    expected_total = (df["quantity_sold"] * df["unit_price"]).round(2)
    if ((df["total_sales"] - expected_total).abs() > 0.01).any():
        errors.append("Column 'total_sales' does not match quantity_sold * unit_price.")

    # Categorical domain checks
    bad_regions = set(df["region"].unique()) - ALLOWED_REGIONS
    if bad_regions:
        errors.append(f"Unexpected region values found: {sorted(bad_regions)}")

    bad_payments = set(df["payment_method"].unique()) - ALLOWED_PAYMENT_METHODS
    if bad_payments:
        errors.append(f"Unexpected payment_method values found: {sorted(bad_payments)}")

    bad_statuses = set(df["order_status"].unique()) - ALLOWED_ORDER_STATUSES
    if bad_statuses:
        errors.append(f"Unexpected order_status values found: {sorted(bad_statuses)}")

    # Duplicate checks
    if df.duplicated().any():
        errors.append(f"Cleaned dataset contains {int(df.duplicated().sum())} exact duplicate rows.")
    if df["order_id"].duplicated().any():
        errors.append(
            f"Cleaned dataset contains {int(df['order_id'].duplicated().sum())} duplicate order_ids."
        )

    # Revenue consistency check for cancelled/returned orders
    non_completed_rev = df.loc[~df["is_revenue_valid"], "net_revenue"]
    if (non_completed_rev != 0.0).any():
        errors.append("Cancelled or Returned orders must have net_revenue equal to 0.0.")

    if errors:
        raise ValueError("Data validation failed:\n- " + "\n- ".join(errors))


def save_and_verify_cleaned_data(
    df: pd.DataFrame, output_path: str | Path = DEFAULT_CLEANED_DATA_PATH
) -> Path:
    """Write the cleaned DataFrame to CSV and verify it reloads cleanly."""
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)

    export_df = df.copy()
    export_df["order_date"] = export_df["order_date"].dt.strftime("%Y-%m-%d")
    export_df.to_csv(target, index=False, encoding="utf-8")

    # Reload verification to guarantee the persisted file is valid and readable
    reloaded = pd.read_csv(target, parse_dates=["order_date"])
    if len(reloaded) != len(df):
        raise ValueError(
            f"Reloaded CSV row count ({len(reloaded)}) does not match cleaned DataFrame ({len(df)})."
        )
    validate_cleaned_data(reloaded)

    return target


if __name__ == "__main__":
    from src.extract import extract_data

    raw_df = extract_data(display_summary=False)
    cleaned_df, clean_audit = clean_sales_data(raw_df)
    validate_cleaned_data(cleaned_df)
    saved_path = save_and_verify_cleaned_data(cleaned_df)
    print(f"Cleaned dataset saved and verified at: {saved_path}")
    print("Cleaning audit:", clean_audit)
