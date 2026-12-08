"""Data extraction module for the Nexlevr_1 reporting pipeline.

Loads raw transactional sales data from CSV or Excel without modifying the
source file, and prints a concise structural overview.
"""

from __future__ import annotations

from pathlib import Path
import pandas as pd


DEFAULT_RAW_DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "raw" / "sales.csv"
SUPPORTED_EXTENSIONS = {".csv", ".xlsx", ".xls"}


def display_extraction_overview(df: pd.DataFrame, source_path: Path) -> None:
    """Print dataset dimensions, column names/dtypes, and the first five records."""
    print("=" * 70)
    print("STEP 1: DATA EXTRACTION OVERVIEW")
    print("=" * 70)
    print(f"Source file       : {source_path}")
    print(f"Dataset shape     : {df.shape[0]} rows x {df.shape[1]} columns")

    print("\nColumn Names and Data Types:")
    for col, dtype in df.dtypes.items():
        print(f"  - {col:<20} : {dtype}")

    print("\nFirst 5 Records:")
    with pd.option_context("display.max_columns", None, "display.width", 140):
        print(df.head(5).to_string(index=False))
    print()


def extract_data(file_path: str | Path = DEFAULT_RAW_DATA_PATH, display_summary: bool = True) -> pd.DataFrame:
    """Read raw sales data from CSV or Excel into a Pandas DataFrame.

    Args:
        file_path: Path to the raw CSV or Excel file.
        display_summary: When True, prints dimensions, schema, and first 5 rows.

    Returns:
        A Pandas DataFrame containing the raw extracted records.

    Raises:
        FileNotFoundError: If the target file does not exist.
        ValueError: If the file extension is unsupported or the file is empty.
    """
    source_path = Path(file_path)

    if not source_path.exists():
        raise FileNotFoundError(
            f"Raw data file not found at '{source_path}'. "
            "Verify the path and ensure the raw dataset is present in data/raw/."
        )

    if not source_path.is_file():
        raise ValueError(f"Expected a file path, but got a directory or invalid target: '{source_path}'.")

    suffix = source_path.suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        raise ValueError(
            f"Unsupported file format '{suffix}'. Supported formats: {sorted(SUPPORTED_EXTENSIONS)}"
        )

    try:
        if suffix == ".csv":
            df = pd.read_csv(source_path)
        else:
            df = pd.read_excel(source_path)
    except pd.errors.EmptyDataError as exc:
        raise ValueError(f"The raw data file '{source_path}' is empty.") from exc
    except ImportError as exc:
        raise ImportError(
            f"Missing optional Excel reader dependency while reading '{source_path}'. "
            "Ensure 'openpyxl' is installed (pip install -r requirements.txt)."
        ) from exc

    if df.empty:
        raise ValueError(f"Loaded dataset from '{source_path}' contains 0 rows.")

    if display_summary:
        display_extraction_overview(df, source_path)

    return df


if __name__ == "__main__":
    try:
        extract_data()
    except Exception as error:
        print(f"[ERROR] Extraction failed: {error}")
        raise SystemExit(1)
