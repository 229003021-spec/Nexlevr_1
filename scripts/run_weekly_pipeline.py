"""Automated weekly reporting pipeline runner for Nexlevr_1 (Day 6).

Reuses the existing Day 2-5 modules to execute the end-to-end reporting workflow:
  1. Extract raw sales dataset
  2. Inspect raw data quality
  3. Clean, validate, and persist cleaned dataset
  4. Run full business analysis and save Day 3 artifacts
  5. Resolve Monday-Sunday reporting period (excluding future-dated records)
  6. Calculate reporting-week KPIs and WoW metrics
  7. Generate rule-based business insights
  8. Generate weekly PDF report (reports/pdf/)
  9. Generate weekly CSV exports (reports/csv/)
 10. Validate generated reports and emit structured logs & summary
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import logging
import os
from pathlib import Path
import sys
from typing import Any

import pandas as pd

# Ensure repository root is importable when invoked as `python scripts/run_weekly_pipeline.py`
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.analysis import DEFAULT_PROCESSED_DIR, run_full_analysis
from src.clean import (
    clean_sales_data,
    save_and_verify_cleaned_data,
    validate_cleaned_data,
)
from src.extract import DEFAULT_RAW_DATA_PATH, extract_data
from src.inspect_data import inspect_data
from src.report_generator import (
    DEFAULT_REPORTS_DIR,
    build_static_dashboard,
    filter_future_transactions,
    generate_weekly_reports,
    resolve_reporting_week,
    validate_generated_reports,
)


DEFAULT_LOG_PATH = PROJECT_ROOT / "logs" / "weekly_pipeline.log"
DEFAULT_SITE_DIR = PROJECT_ROOT / "site"


def configure_logger(log_path: Path) -> logging.Logger:
    """Configure console and file logging for automated pipeline execution."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("nexlevr.weekly_pipeline")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    stream_handler = logging.StreamHandler(sys.stdout)
    stream_handler.setFormatter(formatter)
    logger.addHandler(stream_handler)

    file_handler = logging.FileHandler(log_path, encoding="utf-8")
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    return logger


def run_weekly_pipeline(
    raw_path: Path = DEFAULT_RAW_DATA_PATH,
    source_url: str | None = None,
    processed_dir: Path = DEFAULT_PROCESSED_DIR,
    reports_dir: Path = DEFAULT_REPORTS_DIR,
    log_path: Path = DEFAULT_LOG_PATH,
    week_start: str | None = None,
    reporting_date: str | None = None,
    reference_date: str | None = None,
    strict_calendar_week: bool = False,
    force: bool = False,
    build_site: bool = False,
    site_dir: Path = DEFAULT_SITE_DIR,
) -> dict[str, Any]:
    """Execute the full weekly reporting pipeline and return execution metadata."""
    logger = configure_logger(Path(log_path))
    started_at = datetime.now(timezone.utc)
    logger.info("Pipeline started at %s", started_at.strftime("%Y-%m-%d %H:%M:%S UTC"))

    try:
        # 1. Extract raw data (remote URL/Sheets/API if supplied, else local raw file)
        resolved_source: str | Path = source_url.strip() if source_url and source_url.strip() else raw_path
        raw_df = extract_data(file_path=resolved_source, display_summary=False)
        logger.info("Extracted raw dataset from %s (%d rows, %d columns)", resolved_source, *raw_df.shape)

        # 2. Inspect raw data
        inspection = inspect_data(raw_df, display_report=False)
        logger.info(
            "Inspection complete: exact_duplicates=%d, missing_cells=%d, date_range=%s..%s",
            inspection["exact_duplicates"],
            inspection["missing_total"],
            inspection["date_info"].get("min_date"),
            inspection["date_info"].get("max_date"),
        )

        # 3. Clean, validate, and persist cleaned dataset
        cleaned_df, audit = clean_sales_data(raw_df)
        validate_cleaned_data(cleaned_df)
        cleaned_csv_path = Path(processed_dir) / "sales_cleaned.csv"
        save_and_verify_cleaned_data(cleaned_df, output_path=cleaned_csv_path)

        invalid_dropped = (
            audit["exact_duplicates_removed"]
            + audit["invalid_date_rows_dropped"]
            + audit["invalid_essential_or_status_dropped"]
            + audit["invalid_quantity_or_price_dropped"]
            + audit["duplicate_order_id_dropped"]
        )
        logger.info(
            "Cleaning & validation passed: raw_rows=%d, invalid_or_duplicate_dropped=%d, cleaned_rows=%d",
            audit["raw_rows"],
            invalid_dropped,
            audit["cleaned_rows"],
        )

        # 4. Run full Day 3 analysis and persist JSON/CSV outputs
        analysis_results = run_full_analysis(
            cleaned_path=cleaned_csv_path,
            output_dir=processed_dir,
        )
        logger.info(
            "Day 3 analysis complete: overall_revenue=$%.2f, completed_orders=%d",
            analysis_results["kpis"]["total_revenue"],
            analysis_results["kpis"]["total_orders"],
        )

        # 5. Exclude future-dated records and resolve Monday-Sunday reporting period
        eligible_df, future_excluded = filter_future_transactions(
            cleaned_df, reference_date=reference_date
        )
        if future_excluded > 0:
            logger.warning("Excluded %d future-dated transactions beyond reference date.", future_excluded)

        resolved_week_start, selection_mode = resolve_reporting_week(
            eligible_df,
            week_start=week_start,
            reporting_date=reporting_date,
            reference_date=reference_date,
            strict_calendar_week=strict_calendar_week,
        )
        if selection_mode == "latest_available_fallback":
            logger.warning(
                "Most recently completed calendar week has 0 transactions; "
                "falling back to latest available data week starting %s.",
                resolved_week_start.strftime("%Y-%m-%d"),
            )
        else:
            logger.info(
                "Resolved reporting week %s to %s (mode=%s)",
                resolved_week_start.strftime("%Y-%m-%d"),
                (resolved_week_start.normalize() + pd.Timedelta(days=6)).strftime("%Y-%m-%d"),
                selection_mode,
            )

        # 6-8. Calculate weekly KPIs, insights, and generate PDF & CSV reports
        if_exists_mode = "version" if force else "skip"
        report_result = generate_weekly_reports(
            df=eligible_df,
            reporting_week_start=resolved_week_start,
            reports_dir=reports_dir,
            baseline_df=eligible_df,
            if_exists=if_exists_mode,
        )

        # 9. Validate generated reports
        validate_generated_reports(report_result)

        site_index_path: Path | None = None
        if build_site:
            site_index_path = build_static_dashboard(
                df=eligible_df,
                report_result=report_result,
                site_dir=site_dir,
            )
            logger.info("Built static GitHub Pages dashboard at %s", site_index_path)

        completed_at = datetime.now(timezone.utc)
        duration_sec = (completed_at - started_at).total_seconds()
        kpis = report_result["context"]["kpis"]

        if report_result["skipped"]:
            logger.info(
                "Reports already exist for %s and --force was not set; skipped duplicate generation.",
                kpis["reporting_week_label"],
            )
        else:
            logger.info("Generated PDF report: %s", report_result["pdf_path"])
            for label, path in report_result["csv_paths"].items():
                logger.info("Generated CSV (%s): %s", label, path)

        logger.info(
            "Pipeline completed SUCCESSFULLY in %.2fs at %s",
            duration_sec,
            completed_at.strftime("%Y-%m-%d %H:%M:%S UTC"),
        )

        # 10. Print clear execution summary
        print("=" * 72)
        print("NEXLEVR WEEKLY AUTOMATION PIPELINE SUMMARY")
        print("=" * 72)
        print(f"Status                  : SUCCESS")
        print(f"Reporting Period        : {kpis['reporting_week_label']} ({selection_mode})")
        print(f"Raw Records Processed   : {audit['raw_rows']}")
        print(f"Invalid/Dup Dropped     : {invalid_dropped}")
        print(f"Cleaned Records         : {audit['cleaned_rows']}")
        print(f"Future Rows Excluded    : {future_excluded}")
        print(f"Reporting Week Revenue  : ${kpis['total_revenue']:,.2f}")
        print(f"Reporting Week Orders   : {kpis['total_orders']} completed ({kpis['gross_orders']} gross)")
        print(f"WoW Revenue Growth (%)  : {kpis['wow_revenue_growth_pct']}")
        print(f"PDF Report              : {report_result['pdf_path']}")
        print(f"CSV Reports Dir         : {Path(reports_dir) / 'csv'}")
        print(f"Skipped Duplicate Run   : {report_result['skipped']}")
        print(f"Log File                : {log_path}")
        print("=" * 72)

        return {
            "status": "SUCCESS",
            "started_at": started_at.isoformat(),
            "completed_at": completed_at.isoformat(),
            "selection_mode": selection_mode,
            "audit": audit,
            "invalid_dropped": invalid_dropped,
            "future_excluded": future_excluded,
            "kpis": kpis,
            "report_result": report_result,
            "site_index_path": site_index_path,
            "log_path": Path(log_path),
        }

    except Exception as exc:
        completed_at = datetime.now(timezone.utc)
        logger.exception("Pipeline FAILED at %s: %s", completed_at.strftime("%Y-%m-%d %H:%M:%S UTC"), exc)
        raise


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run the automated weekly business reporting pipeline (Day 6)."
    )
    parser.add_argument("--raw-path", type=Path, default=DEFAULT_RAW_DATA_PATH)
    parser.add_argument(
        "--source-url",
        type=str,
        default=os.environ.get("NEXLEVR_DATA_URL", ""),
        help="Optional remote CSV/Google Sheets/JSON API URL (overrides --raw-path when set).",
    )
    parser.add_argument("--processed-dir", type=Path, default=DEFAULT_PROCESSED_DIR)
    parser.add_argument("--reports-dir", type=Path, default=DEFAULT_REPORTS_DIR)
    parser.add_argument("--log-file", type=Path, default=DEFAULT_LOG_PATH)
    parser.add_argument(
        "--week-start",
        type=str,
        default=None,
        help="Explicit Monday start date (YYYY-MM-DD) for manual reporting.",
    )
    parser.add_argument(
        "--reporting-date",
        type=str,
        default=None,
        help="Any date (YYYY-MM-DD) within the desired Monday-Sunday reporting week.",
    )
    parser.add_argument(
        "--reference-date",
        type=str,
        default=None,
        help="Override 'today' reference date (YYYY-MM-DD) for testing/backfills.",
    )
    parser.add_argument(
        "--strict-calendar-week",
        action="store_true",
        help="Fail instead of falling back if the last completed calendar week has 0 records.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Generate a new versioned report even if reports already exist for the period.",
    )
    parser.add_argument(
        "--build-site",
        action="store_true",
        help="Build static HTML dashboard and report bundle in site/ for GitHub Pages.",
    )
    parser.add_argument("--site-dir", type=Path, default=DEFAULT_SITE_DIR)
    return parser.parse_args()


if __name__ == "__main__":
    args = _parse_args()
    try:
        run_weekly_pipeline(
            raw_path=args.raw_path,
            source_url=args.source_url or None,
            processed_dir=args.processed_dir,
            reports_dir=args.reports_dir,
            log_path=args.log_file,
            week_start=args.week_start,
            reporting_date=args.reporting_date,
            reference_date=args.reference_date,
            strict_calendar_week=args.strict_calendar_week,
            force=args.force,
            build_site=args.build_site,
            site_dir=args.site_dir,
        )
    except Exception as error:
        print(f"[ERROR] Weekly pipeline failed: {error}", file=sys.stderr)
        raise SystemExit(1)
