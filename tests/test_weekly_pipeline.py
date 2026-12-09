"""End-to-end integration tests for scripts/run_weekly_pipeline.py and dashboard/app.py."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from scripts.run_weekly_pipeline import run_weekly_pipeline


PROJECT_ROOT = Path(__file__).resolve().parent.parent


def test_end_to_end_weekly_pipeline_with_logging(
    tmp_path: Path, sample_raw_df: pd.DataFrame
) -> None:
    raw_csv = tmp_path / "raw_sales.csv"
    sample_raw_df.to_csv(raw_csv, index=False)

    processed_dir = tmp_path / "processed"
    reports_dir = tmp_path / "reports"
    site_dir = tmp_path / "site"
    log_file = tmp_path / "logs" / "weekly.log"

    summary = run_weekly_pipeline(
        raw_path=raw_csv,
        processed_dir=processed_dir,
        reports_dir=reports_dir,
        log_path=log_file,
        reference_date="2026-11-30",
        build_site=True,
        site_dir=site_dir,
    )

    assert summary["status"] == "SUCCESS"
    assert summary["audit"]["cleaned_rows"] == 4
    assert summary["kpis"]["reporting_week_start"] == "2026-11-23"
    assert (processed_dir / "sales_cleaned.csv").exists()
    assert (processed_dir / "kpi_summary.json").exists()
    assert (reports_dir / "pdf" / "weekly_report_2026-11-23.pdf").exists()
    assert (reports_dir / "csv" / "weekly_kpi_2026-11-23.csv").exists()
    assert (site_dir / "index.html").exists()

    log_text = log_file.read_text(encoding="utf-8")
    assert "Pipeline started at" in log_text
    assert "Pipeline completed SUCCESSFULLY" in log_text

    # Re-running without force skips duplicate report generation cleanly
    second_run = run_weekly_pipeline(
        raw_path=raw_csv,
        processed_dir=processed_dir,
        reports_dir=reports_dir,
        log_path=log_file,
        reference_date="2026-11-30",
        force=False,
    )
    assert second_run["report_result"]["skipped"] is True


def test_weekly_pipeline_missing_input_logs_and_raises(tmp_path: Path) -> None:
    log_file = tmp_path / "logs" / "failed.log"
    with pytest.raises(FileNotFoundError):
        run_weekly_pipeline(
            raw_path=tmp_path / "does_not_exist.csv",
            processed_dir=tmp_path / "processed",
            reports_dir=tmp_path / "reports",
            log_path=log_file,
        )

    assert "Pipeline FAILED" in log_file.read_text(encoding="utf-8")


def test_streamlit_dashboard_renders_and_filters() -> None:
    cleaned_path = PROJECT_ROOT / "data" / "processed" / "sales_cleaned.csv"
    if not cleaned_path.exists():
        pytest.skip("Cleaned dataset not present for dashboard integration check.")

    at = AppTest.from_file(str(PROJECT_ROOT / "dashboard" / "app.py"), default_timeout=20)
    at.run()
    assert not at.exception

    metrics = {m.label: m.value for m in at.metric}
    assert metrics["Total Revenue"] == "$107,826.02"
    assert metrics["Total Orders (Completed)"] == "653"

    # Apply Region filter and reset
    reg_ms = next(ms for ms in at.sidebar.multiselect if ms.label == "Region")
    reg_ms.set_value(["North"]).run()
    assert not at.exception
    assert {m.label: m.value for m in at.metric}["Total Revenue"] == "$29,525.46"

    reset_btn = next(b for b in at.sidebar.button if b.label == "Reset Filters")
    reset_btn.click().run()
    assert not at.exception
    assert {m.label: m.value for m in at.metric}["Total Revenue"] == "$107,826.02"
