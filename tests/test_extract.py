"""Unit tests for src/extract.py."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pandas as pd
import pytest

from src.extract import extract_data


def test_extract_csv_and_preserve_raw_file(tmp_path: Path, sample_raw_df: pd.DataFrame) -> None:
    csv_path = tmp_path / "sales.csv"
    sample_raw_df.to_csv(csv_path, index=False)
    before_hash = hashlib.sha256(csv_path.read_bytes()).hexdigest()

    loaded = extract_data(csv_path, display_summary=False)

    after_hash = hashlib.sha256(csv_path.read_bytes()).hexdigest()
    assert loaded.shape == sample_raw_df.shape
    assert list(loaded.columns) == list(sample_raw_df.columns)
    assert before_hash == after_hash


def test_extract_excel_file(tmp_path: Path, sample_raw_df: pd.DataFrame) -> None:
    xlsx_path = tmp_path / "sales.xlsx"
    sample_raw_df.to_excel(xlsx_path, index=False)

    loaded = extract_data(xlsx_path, display_summary=False)
    assert loaded.shape == sample_raw_df.shape


def test_extract_missing_file_raises_file_not_found(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="Raw data file not found"):
        extract_data(tmp_path / "missing.csv", display_summary=False)


def test_extract_unsupported_extension_raises_value_error(tmp_path: Path) -> None:
    bad_file = tmp_path / "sales.txt"
    bad_file.write_text("order_id\nORD-1\n", encoding="utf-8")

    with pytest.raises(ValueError, match="Unsupported file format"):
        extract_data(bad_file, display_summary=False)


def test_extract_empty_csv_raises_value_error(tmp_path: Path) -> None:
    empty_csv = tmp_path / "empty.csv"
    empty_csv.write_text("", encoding="utf-8")

    with pytest.raises(ValueError, match="is empty"):
        extract_data(empty_csv, display_summary=False)


class _FakeHTTPResponse:
    def __init__(self, payload: bytes, content_type: str) -> None:
        self._payload = payload
        self.headers = {"Content-Type": content_type}

    def read(self) -> bytes:
        return self._payload

    def __enter__(self):
        return self

    def __exit__(self, *args) -> None:
        return None


def test_extract_from_remote_csv_and_json_api(
    monkeypatch: pytest.MonkeyPatch, sample_raw_df: pd.DataFrame
) -> None:
    csv_bytes = sample_raw_df.to_csv(index=False).encode("utf-8")
    monkeypatch.setattr(
        "src.extract.urlopen",
        lambda req, timeout=30: _FakeHTTPResponse(csv_bytes, "text/csv; charset=utf-8"),
    )
    loaded_csv = extract_data("https://example.com/sheet.csv", display_summary=False)
    assert loaded_csv.shape == sample_raw_df.shape

    json_bytes = json.dumps({"data": sample_raw_df.to_dict(orient="records")}).encode("utf-8")
    monkeypatch.setattr(
        "src.extract.urlopen",
        lambda req, timeout=30: _FakeHTTPResponse(json_bytes, "application/json"),
    )
    loaded_json = extract_data("https://api.example.com/sales", display_summary=False)
    assert loaded_json.shape == sample_raw_df.shape
