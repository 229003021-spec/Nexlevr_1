"""Data extraction module for the Nexlevr_1 reporting pipeline.

Loads raw transactional sales data from a local file (CSV/Excel) or a remote
HTTP(S) source (published Google Sheets CSV export, CSV endpoint, or JSON API)
without modifying existing raw files.
"""

from __future__ import annotations

import io
import json
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

import pandas as pd


DEFAULT_RAW_DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "raw" / "sales.csv"
SUPPORTED_EXTENSIONS = {".csv", ".xlsx", ".xls"}


def display_extraction_overview(df: pd.DataFrame, source_label: str | Path) -> None:
    """Print dataset dimensions, column names/dtypes, and the first five records."""
    print("=" * 70)
    print("STEP 1: DATA EXTRACTION OVERVIEW")
    print("=" * 70)
    print(f"Source            : {source_label}")
    print(f"Dataset shape     : {df.shape[0]} rows x {df.shape[1]} columns")

    print("\nColumn Names and Data Types:")
    for col, dtype in df.dtypes.items():
        print(f"  - {col:<20} : {dtype}")

    print("\nFirst 5 Records:")
    with pd.option_context("display.max_columns", None, "display.width", 140):
        print(df.head(5).to_string(index=False))
    print()


def _is_url(source: str | Path) -> bool:
    return isinstance(source, str) and source.strip().lower().startswith(("http://", "https://"))


def extract_from_url(url: str, timeout: int = 30) -> pd.DataFrame:
    """Fetch sales data from a published Google Sheets CSV URL, CSV endpoint, or JSON API."""
    req = Request(url, headers={"User-Agent": "Nexlevr-Reporting-Pipeline/1.0"})
    try:
        with urlopen(req, timeout=timeout) as response:
            content_type = (response.headers.get("Content-Type") or "").lower()
            raw_bytes = response.read()
    except URLError as exc:
        raise ConnectionError(f"Failed to fetch remote dataset from '{url}': {exc}") from exc

    text = raw_bytes.decode("utf-8-sig").strip()
    if not text:
        raise ValueError(f"Remote dataset returned from '{url}' is empty.")

    if "json" in content_type or text.startswith(("[", "{")):
        payload = json.loads(text)
        if isinstance(payload, dict):
            for key in ("data", "records", "rows", "items", "results"):
                if isinstance(payload.get(key), list):
                    payload = payload[key]
                    break
            else:
                raise ValueError(
                    f"JSON payload from '{url}' must be a list of records or contain a list under data/records."
                )
        df = pd.DataFrame(payload)
    else:
        df = pd.read_csv(io.StringIO(text))

    if df.empty:
        raise ValueError(f"Remote dataset from '{url}' contains 0 rows.")
    return df


def extract_data(
    file_path: str | Path = DEFAULT_RAW_DATA_PATH,
    display_summary: bool = True,
    timeout: int = 30,
) -> pd.DataFrame:
    """Read raw sales data from a local CSV/Excel path or an HTTP(S) URL.

    Args:
        file_path: Local path (`.csv`, `.xlsx`, `.xls`) or HTTP(S) URL (Google Sheets CSV / API).
        display_summary: When True, prints dimensions, schema, and first 5 rows.
        timeout: Request timeout in seconds when fetching from a URL.

    Returns:
        A Pandas DataFrame containing the raw extracted records.
    """
    if _is_url(file_path):
        url = str(file_path).strip()
        df = extract_from_url(url, timeout=timeout)
        if display_summary:
            display_extraction_overview(df, url)
        return df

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
