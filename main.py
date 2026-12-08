"""Main entry point for Phase 1 (Day 1 & Day 2) of the Nexlevr_1 pipeline.

Executes the end-to-end extraction, inspection, cleaning, validation, and
persistence sequence without modifying the original raw dataset.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

from src.clean import (
    DEFAULT_CLEANED_DATA_PATH,
    clean_sales_data,
    save_and_verify_cleaned_data,
    validate_cleaned_data,
)
from src.extract import DEFAULT_RAW_DATA_PATH, extract_data
from src.inspect_data import inspect_data


def print_execution_summary(
    raw_path: Path,
    cleaned_path: Path,
    audit: dict,
    cleaned_df,
) -> None:
    """Print a clear summary of pipeline inputs, transformations, and outputs."""
    min_date = cleaned_df["order_date"].min().strftime("%Y-%m-%d")
    max_date = cleaned_df["order_date"].max().strftime("%Y-%m-%d")
    total_net_revenue = float(cleaned_df["net_revenue"].sum())

    print("=" * 70)
    print("STEP 3-5: CLEANING, VALIDATION & EXECUTION SUMMARY")
    print("=" * 70)
    print(f"Raw dataset (unchanged)          : {raw_path}")
    print(f"Cleaned dataset (verified CSV)   : {cleaned_path}")
    print(f"Raw record count                 : {audit['raw_rows']}")
    print(f"Exact duplicates removed         : {audit['exact_duplicates_removed']}")
    print(f"Invalid/missing dates dropped    : {audit['invalid_date_rows_dropped']}")
    print(f"Invalid keys/statuses dropped    : {audit['invalid_essential_or_status_dropped']}")
    print(f"Invalid qty/price rows dropped   : {audit['invalid_quantity_or_price_dropped']}")
    print(f"Duplicate order_ids dropped      : {audit['duplicate_order_id_dropped']}")
    print(f"Missing total_sales recomputed   : {audit['missing_total_sales_recomputed']}")
    print(f"Mismatched total_sales corrected : {audit['mismatched_total_sales_corrected']}")
    print("-" * 70)
    print(f"Final cleaned record count       : {audit['cleaned_rows']}")
    print(f"  - Completed orders             : {audit['completed_orders']}")
    print(f"  - Cancelled orders (retained)  : {audit['cancelled_orders']}")
    print(f"  - Returned orders (retained)   : {audit['returned_orders']}")
    print(f"Cleaned date range               : {min_date} to {max_date}")
    print(f"Realized Net Revenue (Completed) : ${total_net_revenue:,.2f}")
    print("Validation status                : PASSED (in-memory & reloaded CSV)")
    print("=" * 70)


def run_pipeline(raw_path: Path, output_path: Path) -> int:
    """Run extraction, inspection, cleaning, validation, and saving."""
    try:
        # 1. Extract raw data
        raw_df = extract_data(file_path=raw_path, display_summary=True)

        # 2. Inspect raw dataset
        inspect_data(raw_df, display_report=True)

        # 3. Clean dataset
        cleaned_df, audit = clean_sales_data(raw_df)

        # 4. Validate cleaned dataset
        validate_cleaned_data(cleaned_df)

        # 5. Save and verify cleaned dataset
        saved_path = save_and_verify_cleaned_data(cleaned_df, output_path=output_path)

        # 6. Print execution summary
        print_execution_summary(raw_path, saved_path, audit, cleaned_df)
        return 0

    except FileNotFoundError as exc:
        print(f"[ERROR] Input file missing: {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"[ERROR] Data validation or parsing error:\n{exc}", file=sys.stderr)
        return 1
    except Exception as exc:  # pragma: no cover - defensive fallback
        print(f"[ERROR] Unexpected pipeline failure: {exc}", file=sys.stderr)
        return 1


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run Day 1 & Day 2 data extraction, inspection, cleaning, and validation."
    )
    parser.add_argument(
        "--raw-path",
        type=Path,
        default=DEFAULT_RAW_DATA_PATH,
        help=f"Path to raw CSV/Excel input (default: {DEFAULT_RAW_DATA_PATH})",
    )
    parser.add_argument(
        "--output-path",
        type=Path,
        default=DEFAULT_CLEANED_DATA_PATH,
        help=f"Path to write cleaned CSV (default: {DEFAULT_CLEANED_DATA_PATH})",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    raise SystemExit(run_pipeline(args.raw_path, args.output_path))
