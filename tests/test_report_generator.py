"""Unit tests for src/report_generator.py."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from pypdf import PdfReader
import pytest

from src.report_generator import (
    build_static_dashboard,
    filter_future_transactions,
    generate_weekly_reports,
    resolve_reporting_week,
    validate_generated_reports,
)


def test_filter_future_transactions_excludes_future_dates(
    sample_cleaned_df: pd.DataFrame,
) -> None:
    future_row = sample_cleaned_df.iloc[[0]].copy()
    future_row["order_id"] = "ORD-999"
    future_row["order_date"] = pd.Timestamp("2099-01-01")
    combined = pd.concat([sample_cleaned_df, future_row], ignore_index=True)

    filtered, excluded = filter_future_transactions(combined, reference_date="2026-12-01")
    assert excluded == 1
    assert "ORD-999" not in set(filtered["order_id"])


def test_resolve_reporting_week_modes(sample_cleaned_df: pd.DataFrame) -> None:
    # Explicit reporting date inside week 2026-11-23..2026-11-29
    ws, mode = resolve_reporting_week(sample_cleaned_df, reporting_date="2026-11-26")
    assert ws.strftime("%Y-%m-%d") == "2026-11-23"
    assert mode == "explicit_reporting_date"

    # Automatic scheduled mode on Monday 2026-11-30 targets 2026-11-23..2026-11-29
    ws_auto, mode_auto = resolve_reporting_week(sample_cleaned_df, reference_date="2026-11-30")
    assert ws_auto.strftime("%Y-%m-%d") == "2026-11-23"
    assert mode_auto == "last_completed_calendar_week"

    # Automatic mode months later falls back to latest available week unless strict
    ws_fb, mode_fb = resolve_reporting_week(sample_cleaned_df, reference_date="2027-02-01")
    assert ws_fb.strftime("%Y-%m-%d") == "2026-11-23"
    assert mode_fb == "latest_available_fallback"

    with pytest.raises(ValueError, match="has no transactions"):
        resolve_reporting_week(
            sample_cleaned_df,
            reference_date="2027-02-01",
            strict_calendar_week=True,
        )


def test_generate_and_validate_pdf_csv_reports_into_subdirs(
    tmp_path: Path, sample_cleaned_df: pd.DataFrame
) -> None:
    result = generate_weekly_reports(
        df=sample_cleaned_df,
        reporting_week_start="2026-11-23",
        reports_dir=tmp_path,
        baseline_df=sample_cleaned_df,
    )
    validate_generated_reports(result)

    assert result["pdf_path"].parent == tmp_path / "pdf"
    assert result["pdf_path"].name == "weekly_report_2026-11-23.pdf"
    assert result["csv_paths"]["kpi_summary"].parent == tmp_path / "csv"
    assert result["csv_paths"]["kpi_summary"].name == "weekly_kpi_2026-11-23.csv"

    reader = PdfReader(str(result["pdf_path"]))
    pdf_text = "\n".join(p.extract_text() or "" for p in reader.pages)
    assert "NEXLEVR" in pdf_text
    assert "$300.00" in pdf_text

    # Re-running with if_exists="skip" avoids duplicate generation
    skipped_res = generate_weekly_reports(
        df=sample_cleaned_df,
        reporting_week_start="2026-11-23",
        reports_dir=tmp_path,
        baseline_df=sample_cleaned_df,
        if_exists="skip",
    )
    assert skipped_res["skipped"] is True

    # Re-running with if_exists="version" writes _v2 without overwriting original
    versioned_res = generate_weekly_reports(
        df=sample_cleaned_df,
        reporting_week_start="2026-11-23",
        reports_dir=tmp_path,
        baseline_df=sample_cleaned_df,
        if_exists="version",
    )
    assert versioned_res["pdf_path"].name == "weekly_report_2026-11-23_v2.pdf"
    assert result["pdf_path"].exists() and versioned_res["pdf_path"].exists()


def test_first_week_missing_prior_and_empty_period(
    tmp_path: Path, sample_cleaned_df: pd.DataFrame
) -> None:
    first_week = generate_weekly_reports(
        df=sample_cleaned_df,
        reporting_week_start="2026-11-16",
        reports_dir=tmp_path,
        baseline_df=sample_cleaned_df,
    )
    assert first_week["context"]["kpis"]["wow_revenue_growth_pct"] is None
    validate_generated_reports(first_week)

    with pytest.raises(ValueError, match="No order records found"):
        generate_weekly_reports(
            df=sample_cleaned_df,
            reporting_week_start="2026-01-05",
            reports_dir=tmp_path,
            baseline_df=sample_cleaned_df,
        )


def test_build_static_dashboard_creates_html_and_copies_reports(
    tmp_path: Path, sample_cleaned_df: pd.DataFrame
) -> None:
    reports_dir = tmp_path / "reports"
    site_dir = tmp_path / "site"
    report_res = generate_weekly_reports(
        df=sample_cleaned_df,
        reporting_week_start="2026-11-23",
        reports_dir=reports_dir,
        baseline_df=sample_cleaned_df,
    )
    index_path = build_static_dashboard(
        df=sample_cleaned_df,
        report_result=report_res,
        site_dir=site_dir,
    )
    assert index_path.exists()
    html_text = index_path.read_text(encoding="utf-8")
    assert "NEXLEVR" in html_text
    assert "$500.00" in html_text
    assert "$300.00" in html_text
    assert (site_dir / "reports" / "weekly_report_2026-11-23.pdf").exists()
    assert (site_dir / "reports" / "weekly_kpi_2026-11-23.csv").exists()
