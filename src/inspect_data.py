"""Data inspection module for the Nexlevr_1 reporting pipeline.

Performs read-only profiling on the extracted DataFrame: missing values,
duplicates, data types, unique values, numerical summaries, and date bounds.
"""

from __future__ import annotations

from typing import Any
import pandas as pd


CATEGORICAL_COLUMNS = [
    "order_status",
    "region",
    "payment_method",
    "product_category",
]
NUMERIC_COLUMNS = ["quantity_sold", "unit_price", "total_sales"]
DATE_FORMATS = ("%Y-%m-%d", "%Y/%m/%d", "%d-%m-%Y")


def parse_dates_safely(series: pd.Series) -> pd.Series:
    """Parse mixed known date formats without swapping day and month."""
    cleaned_text = series.astype("string").str.strip()
    parsed = pd.Series(pd.NaT, index=series.index, dtype="datetime64[ns]")

    for fmt in DATE_FORMATS:
        unparsed_mask = parsed.isna() & cleaned_text.notna()
        if not unparsed_mask.any():
            break
        parsed.loc[unparsed_mask] = pd.to_datetime(
            cleaned_text.loc[unparsed_mask],
            format=fmt,
            errors="coerce",
        )

    # Final fallback for any other standard ISO-like timestamp formats
    remaining_mask = parsed.isna() & cleaned_text.notna()
    if remaining_mask.any():
        parsed.loc[remaining_mask] = pd.to_datetime(
            cleaned_text.loc[remaining_mask],
            format="mixed",
            errors="coerce",
        )

    return parsed


def inspect_data(df: pd.DataFrame, display_report: bool = True) -> dict[str, Any]:
    """Inspect data quality, schema, distributions, numeric stats, and dates.

    Args:
        df: Raw extracted Pandas DataFrame (left unmodified).
        display_report: When True, prints a formatted diagnostic report.

    Returns:
        Dictionary summarizing key inspection metrics for downstream reporting.
    """
    total_rows, total_cols = df.shape

    # Missing value analysis
    missing_counts = df.isna().sum()
    missing_pct = (missing_counts / total_rows * 100).round(2)
    missing_df = pd.DataFrame(
        {"missing_count": missing_counts, "missing_pct": missing_pct}
    )

    # Duplicate analysis
    exact_duplicates = int(df.duplicated().sum())
    duplicate_order_ids = (
        int(df["order_id"].duplicated().sum()) if "order_id" in df.columns else 0
    )

    # Unique value counts
    unique_counts = df.nunique(dropna=True)

    # Coerced numerical summary (captures invalid strings safely for profiling)
    numeric_stats: dict[str, pd.Series] = {}
    coerced_invalid_counts: dict[str, int] = {}
    non_positive_counts: dict[str, int] = {}

    for col in NUMERIC_COLUMNS:
        if col in df.columns:
            coerced = pd.to_numeric(df[col], errors="coerce")
            coerced_invalid_counts[col] = int(coerced.isna().sum() - df[col].isna().sum())
            non_positive_counts[col] = int((coerced <= 0).sum())
            numeric_stats[col] = coerced.describe().round(2)

    # Date range analysis
    date_info: dict[str, Any] = {}
    if "order_date" in df.columns:
        parsed_dates = parse_dates_safely(df["order_date"])
        valid_dates = parsed_dates.dropna()
        date_info = {
            "valid_count": int(valid_dates.shape[0]),
            "invalid_or_missing_count": int(parsed_dates.isna().sum()),
            "min_date": valid_dates.min().strftime("%Y-%m-%d") if not valid_dates.empty else None,
            "max_date": valid_dates.max().strftime("%Y-%m-%d") if not valid_dates.empty else None,
        }

    summary = {
        "total_rows": total_rows,
        "total_columns": total_cols,
        "exact_duplicates": exact_duplicates,
        "duplicate_order_ids": duplicate_order_ids,
        "missing_total": int(missing_counts.sum()),
        "coerced_invalid_numeric": coerced_invalid_counts,
        "non_positive_numeric": non_positive_counts,
        "date_info": date_info,
    }

    if display_report:
        print("=" * 70)
        print("STEP 2: RAW DATA INSPECTION REPORT")
        print("=" * 70)
        print(f"Records: {total_rows} | Columns: {total_cols}")

        print("\n1. Data Types:")
        for col, dtype in df.dtypes.items():
            print(f"  - {col:<20} : {dtype}")

        print("\n2. Missing Value Analysis:")
        print(missing_df.to_string())

        print("\n3. Duplicate Record Analysis:")
        print(f"  - Exact duplicate rows : {exact_duplicates}")
        print(f"  - Duplicate order_ids  : {duplicate_order_ids}")

        print("\n4. Unique Values per Column:")
        for col, cnt in unique_counts.items():
            print(f"  - {col:<20} : {cnt}")

        print("\n5. Categorical Value Distributions (raw):")
        for col in CATEGORICAL_COLUMNS:
            if col in df.columns:
                print(f"\n  [{col}]")
                vc = df[col].value_counts(dropna=False)
                for val, count in vc.items():
                    label = "<MISSING>" if pd.isna(val) else repr(val)
                    print(f"    {label:<26} : {count}")

        print("\n6. Numerical Summary Statistics (coerced to numeric):")
        if numeric_stats:
            stats_df = pd.DataFrame(numeric_stats)
            print(stats_df.to_string())
            for col in NUMERIC_COLUMNS:
                if col in coerced_invalid_counts:
                    print(
                        f"  - {col:<15}: non-numeric entries={coerced_invalid_counts[col]}, "
                        f"non-positive (<= 0)={non_positive_counts[col]}"
                    )

        print("\n7. Date Range Inspection (order_date):")
        if date_info:
            print(f"  - Valid dates              : {date_info['valid_count']}")
            print(f"  - Missing / invalid dates  : {date_info['invalid_or_missing_count']}")
            print(f"  - Minimum order date       : {date_info['min_date']}")
            print(f"  - Maximum order date       : {date_info['max_date']}")
        print()

    return summary


if __name__ == "__main__":
    from src.extract import extract_data

    raw_df = extract_data(display_summary=False)
    inspect_data(raw_df, display_report=True)
