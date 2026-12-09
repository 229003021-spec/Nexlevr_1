"""Automated weekly PDF & CSV report generator for Nexlevr_1 (Day 5).

Produces executive-ready ReportLab PDF reports (with embedded Matplotlib charts)
and structured CSV exports for any selected Monday-Sunday reporting week,
using the exact same calculation modules as the Day 3 pipeline and Day 4 dashboard.
"""

from __future__ import annotations

import argparse
from datetime import date, datetime, timezone
import html
from pathlib import Path
import shutil
import tempfile
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import plotly.express as px
from pypdf import PdfReader
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    HRFlowable,
    Image,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from src.analysis import (
    DEFAULT_CLEANED_PATH,
    analyze_categories,
    analyze_daily_sales,
    analyze_products,
    analyze_regions,
    analyze_weekly_sales,
    load_cleaned_data,
)
from src.insights import generate_business_insights
from src.kpi import add_time_dimensions, calculate_kpis


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_REPORTS_DIR = PROJECT_ROOT / "reports"

# Corporate palette matching the Day 4 Streamlit dashboard
NAVY_HEX = "#0F2942"
TEAL_HEX = "#0D9488"
SLATE_HEX = "#475569"
LIGHT_BG_HEX = "#F1F5F9"


def get_available_weeks(df: pd.DataFrame) -> pd.DataFrame:
    """Return sorted Monday-Sunday reporting weeks available in `df` (newest first)."""
    enriched = add_time_dimensions(df)
    weeks = (
        enriched[["week_start", "week_end", "week_label"]]
        .drop_duplicates()
        .sort_values("week_start", ascending=False)
        .reset_index(drop=True)
    )
    return weeks


def filter_future_transactions(
    df: pd.DataFrame,
    reference_date: pd.Timestamp | date | str | None = None,
) -> tuple[pd.DataFrame, int]:
    """Exclude transactions dated after `reference_date` (defaults to today)."""
    ref_ts = (
        pd.Timestamp.today().normalize()
        if reference_date is None
        else pd.Timestamp(reference_date).normalize()
    )
    dates = pd.to_datetime(df["order_date"]).dt.normalize()
    valid_mask = dates <= ref_ts
    excluded_count = int((~valid_mask).sum())
    return df.loc[valid_mask].copy(), excluded_count


def resolve_reporting_week(
    df: pd.DataFrame,
    week_start: pd.Timestamp | date | str | None = None,
    reporting_date: pd.Timestamp | date | str | None = None,
    reference_date: pd.Timestamp | date | str | None = None,
    strict_calendar_week: bool = False,
) -> tuple[pd.Timestamp, str]:
    """Determine the Monday-Sunday reporting week start date and selection mode.

    Convention:
      - Reporting weeks always span Monday (weekday=0) through Sunday (weekday=6).
      - If `week_start` is explicitly provided, align to its Monday and validate data exists.
      - If `reporting_date` is provided, select the Monday-Sunday week containing that date.
      - Otherwise (scheduled mode), target the most recently completed calendar week
        prior to `reference_date` (`current_monday - 7 days`). If that week has no
        transactions and `strict_calendar_week` is False, fall back to the latest
        available reporting week in `df`.
    """
    if df.empty:
        raise ValueError("Cannot resolve a reporting week from an empty dataset.")

    enriched = add_time_dimensions(df)
    available_starts = sorted(enriched["week_start"].unique())

    if week_start is not None:
        ts = pd.Timestamp(week_start).normalize()
        aligned = (ts - pd.Timedelta(days=ts.weekday())).normalize()
        if aligned not in available_starts:
            raise ValueError(
                f"No order records found for requested reporting week "
                f"{aligned:%Y-%m-%d} to {(aligned + pd.Timedelta(days=6)):%Y-%m-%d}."
            )
        return aligned, "explicit_week_start"

    if reporting_date is not None:
        ts = pd.Timestamp(reporting_date).normalize()
        aligned = (ts - pd.Timedelta(days=ts.weekday())).normalize()
        if aligned not in available_starts:
            raise ValueError(
                f"No order records found for reporting week containing {ts:%Y-%m-%d} "
                f"({aligned:%Y-%m-%d} to {(aligned + pd.Timedelta(days=6)):%Y-%m-%d})."
            )
        return aligned, "explicit_reporting_date"

    ref_ts = (
        pd.Timestamp.today().normalize()
        if reference_date is None
        else pd.Timestamp(reference_date).normalize()
    )
    current_monday = (ref_ts - pd.Timedelta(days=ref_ts.weekday())).normalize()
    last_completed_monday = (current_monday - pd.Timedelta(days=7)).normalize()

    if last_completed_monday in available_starts:
        return last_completed_monday, "last_completed_calendar_week"

    if strict_calendar_week:
        raise ValueError(
            f"Last completed calendar week ({last_completed_monday:%Y-%m-%d} to "
            f"{(last_completed_monday + pd.Timedelta(days=6)):%Y-%m-%d}) has no transactions."
        )

    latest_available = pd.Timestamp(max(available_starts)).normalize()
    return latest_available, "latest_available_fallback"


def resolve_non_overwriting_path(target_path: Path) -> Path:
    """Return `target_path` if free, otherwise append `_v2`, `_v3`, ... to avoid overwriting."""
    if not target_path.exists():
        return target_path

    stem = target_path.stem
    suffix = target_path.suffix
    parent = target_path.parent
    counter = 2
    while True:
        candidate = parent / f"{stem}_v{counter}{suffix}"
        if not candidate.exists():
            return candidate
        counter += 1


def prepare_weekly_report_context(
    df: pd.DataFrame,
    reporting_week_start: pd.Timestamp | str | None = None,
    baseline_df: pd.DataFrame | None = None,
) -> dict[str, Any]:
    """Build all KPIs, tables, and insights for a specific reporting week.

    Raises:
        ValueError: If `df` is empty or the selected reporting week has no orders.
    """
    if df.empty:
        raise ValueError("Cannot generate a weekly report from an empty dataset.")

    enriched = add_time_dimensions(df)
    history = add_time_dimensions(baseline_df) if baseline_df is not None else enriched

    if reporting_week_start is None:
        week_start_ts = enriched["week_start"].max()
    else:
        week_start_ts = pd.Timestamp(reporting_week_start).normalize()

    week_end_ts = week_start_ts + pd.Timedelta(days=6)
    week_df = enriched.loc[enriched["week_start"] == week_start_ts].copy()

    if week_df.empty:
        raise ValueError(
            f"No order records found for reporting week {week_start_ts:%Y-%m-%d} to {week_end_ts:%Y-%m-%d}. "
            "Select a week that contains transactional data."
        )

    kpis = calculate_kpis(
        week_df,
        reference_week_start=week_start_ts,
        baseline_df=history,
    )

    daily_week_df = analyze_daily_sales(week_df)
    product_week_df = analyze_products(week_df)
    category_week_df = analyze_categories(week_df)
    region_week_df = analyze_regions(week_df)

    # Trailing weekly trend up through the selected reporting week for visual context
    trailing_df = history.loc[history["week_start"] <= week_start_ts].copy()
    trailing_weekly_df = analyze_weekly_sales(trailing_df).tail(8).reset_index(drop=True)

    insights = generate_business_insights(
        kpis=kpis,
        weekly_df=None,
        product_df=product_week_df,
        category_df=category_week_df,
        region_df=region_week_df,
    )

    kpi_summary_df = pd.DataFrame(
        [
            {
                "reporting_week_start": kpis["reporting_week_start"],
                "reporting_week_end": kpis["reporting_week_end"],
                "reporting_week_label": kpis["reporting_week_label"],
                "total_revenue": kpis["total_revenue"],
                "previous_week_revenue": kpis["previous_week_revenue"],
                "wow_revenue_growth_pct": kpis["wow_revenue_growth_pct"],
                "total_orders": kpis["total_orders"],
                "gross_orders": kpis["gross_orders"],
                "cancelled_orders": kpis["cancelled_orders"],
                "returned_orders": kpis["returned_orders"],
                "total_quantity_sold": kpis["total_quantity_sold"],
                "average_order_value": kpis["average_order_value"],
                "total_customers": kpis["total_customers"],
                "best_selling_product": kpis["best_selling_product"]["product_name"],
                "top_performing_category": kpis["best_performing_category"]["product_category"],
                "best_performing_region": kpis["best_performing_region"]["region"],
            }
        ]
    )

    weekly_sales_export_df = week_df.sort_values(["order_date", "order_id"]).copy()
    weekly_sales_export_df["order_date"] = weekly_sales_export_df["order_date"].dt.strftime("%Y-%m-%d")
    weekly_sales_export_df["week_start"] = weekly_sales_export_df["week_start"].dt.strftime("%Y-%m-%d")
    weekly_sales_export_df["week_end"] = weekly_sales_export_df["week_end"].dt.strftime("%Y-%m-%d")

    return {
        "week_start": week_start_ts,
        "week_end": week_end_ts,
        "week_start_str": week_start_ts.strftime("%Y-%m-%d"),
        "week_end_str": week_end_ts.strftime("%Y-%m-%d"),
        "kpis": kpis,
        "insights": insights,
        "kpi_summary_df": kpi_summary_df,
        "daily_week_df": daily_week_df,
        "trailing_weekly_df": trailing_weekly_df,
        "product_week_df": product_week_df,
        "category_week_df": category_week_df,
        "region_week_df": region_week_df,
        "weekly_sales_df": weekly_sales_export_df,
    }


def _create_report_charts(context: dict[str, Any], tmp_dir: Path) -> dict[str, Path]:
    """Render clean Matplotlib PNG charts into `tmp_dir` for PDF embedding."""
    chart_paths: dict[str, Path] = {}

    # 1. Trailing Weekly Revenue Trend
    trailing = context["trailing_weekly_df"]
    if not trailing.empty:
        fig, ax = plt.subplots(figsize=(6.8, 2.5), dpi=180)
        labels = trailing["week_start"].dt.strftime("%m-%d")
        revs = trailing["total_revenue"]
        bar_colors = [
            TEAL_HEX if ws == context["week_start"] else "#94A3B8"
            for ws in trailing["week_start"]
        ]
        bars = ax.bar(labels, revs, color=bar_colors, width=0.55)
        ax.set_title("Trailing Weekly Realized Revenue (Selected Week Highlighted)", fontsize=10, fontweight="bold", color=NAVY_HEX, pad=8)
        ax.set_ylabel("Revenue (USD)", fontsize=8.5, color=SLATE_HEX)
        ax.tick_params(axis="both", labelsize=8, colors=SLATE_HEX)
        ax.grid(axis="y", linestyle="--", alpha=0.35)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        for bar, val in zip(bars, revs):
            ax.text(
                bar.get_x() + bar.get_width() / 2,
                bar.get_height(),
                f"${val:,.0f}",
                ha="center",
                va="bottom",
                fontsize=7,
                color=NAVY_HEX,
            )
        fig.tight_layout()
        trend_path = tmp_dir / "weekly_trend.png"
        fig.savefig(trend_path)
        plt.close(fig)
        chart_paths["weekly_trend"] = trend_path

    # 2. Category Revenue + Regional Revenue Side-by-Side
    cat_df = context["category_week_df"]
    reg_df = context["region_week_df"]
    if not cat_df.empty and not reg_df.empty:
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(6.8, 2.5), dpi=180)

        cat_sorted = cat_df.sort_values("total_revenue", ascending=True)
        ax1.barh(cat_sorted["product_category"], cat_sorted["total_revenue"], color=NAVY_HEX, height=0.55)
        ax1.set_title("Revenue by Category", fontsize=9.5, fontweight="bold", color=NAVY_HEX, pad=6)
        ax1.set_xlabel("Revenue (USD)", fontsize=8, color=SLATE_HEX)
        ax1.tick_params(axis="both", labelsize=7.5, colors=SLATE_HEX)
        ax1.grid(axis="x", linestyle="--", alpha=0.35)
        ax1.spines["top"].set_visible(False)
        ax1.spines["right"].set_visible(False)

        reg_sorted = reg_df.sort_values("total_revenue", ascending=True)
        ax2.barh(reg_sorted["region"], reg_sorted["total_revenue"], color=TEAL_HEX, height=0.55)
        ax2.set_title("Revenue by Region", fontsize=9.5, fontweight="bold", color=NAVY_HEX, pad=6)
        ax2.set_xlabel("Revenue (USD)", fontsize=8, color=SLATE_HEX)
        ax2.tick_params(axis="both", labelsize=7.5, colors=SLATE_HEX)
        ax2.grid(axis="x", linestyle="--", alpha=0.35)
        ax2.spines["top"].set_visible(False)
        ax2.spines["right"].set_visible(False)

        fig.tight_layout()
        breakdown_path = tmp_dir / "category_region.png"
        fig.savefig(breakdown_path)
        plt.close(fig)
        chart_paths["category_region"] = breakdown_path

    return chart_paths


def _fmt_wow(value: float | None) -> str:
    if value is None:
        return "N/A"
    sign = "+" if value > 0 else ""
    return f"{sign}{value:.2f}%"


def _build_pdf_document(context: dict[str, Any], output_pdf_path: Path) -> Path:
    """Render a formatted ReportLab executive weekly PDF report."""
    output_pdf_path.parent.mkdir(parents=True, exist_ok=True)
    generated_ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    kpis = context["kpis"]

    styles = getSampleStyleSheet()
    brand_style = ParagraphStyle(
        "NexlevrBrand",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=10,
        textColor=colors.HexColor(TEAL_HEX),
        spaceAfter=2,
    )
    title_style = ParagraphStyle(
        "ReportTitle",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=20,
        leading=24,
        textColor=colors.HexColor(NAVY_HEX),
        alignment=0,
        spaceAfter=4,
    )
    subtitle_style = ParagraphStyle(
        "ReportSub",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9.5,
        textColor=colors.HexColor(SLATE_HEX),
        spaceAfter=10,
    )
    heading_style = ParagraphStyle(
        "SectionHeading",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=12,
        leading=15,
        textColor=colors.HexColor(NAVY_HEX),
        spaceBefore=12,
        spaceAfter=6,
    )
    body_style = ParagraphStyle(
        "BodyTextCustom",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9.5,
        leading=13.5,
        textColor=colors.HexColor("#1E293B"),
        spaceAfter=4,
    )
    footer_style = ParagraphStyle(
        "FooterStyle",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8,
        textColor=colors.HexColor(SLATE_HEX),
    )

    doc = SimpleDocTemplate(
        str(output_pdf_path),
        pagesize=letter,
        leftMargin=0.6 * inch,
        rightMargin=0.6 * inch,
        topMargin=0.55 * inch,
        bottomMargin=0.55 * inch,
        title=f"NEXLEVR Weekly Business Report ({kpis['reporting_week_label']})",
        author="NEXLEVR Automated Reporting Pipeline",
    )

    story: list[Any] = []

    # 1-3. NEXLEVR Branding, Title, Reporting Period, Timestamp
    story.append(Paragraph("NEXLEVR  |  AUTOMATED BUSINESS INTELLIGENCE & WEEKLY REPORTING", brand_style))
    story.append(Paragraph("Weekly Business Performance Report", title_style))
    story.append(
        Paragraph(
            f"<b>Reporting Period:</b> {kpis['reporting_week_label']} (Monday–Sunday) &nbsp;&nbsp;|&nbsp;&nbsp; "
            f"<b>Generated:</b> {generated_ts}",
            subtitle_style,
        )
    )
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor(NAVY_HEX), spaceAfter=10))

    # 4. Executive Summary
    story.append(Paragraph("1. Executive Summary", heading_style))
    wow_str = _fmt_wow(kpis["wow_revenue_growth_pct"])
    prev_rev_str = (
        f"${kpis['previous_week_revenue']:,.2f}"
        if kpis["previous_week_revenue"] is not None
        else "N/A (no prior week data)"
    )
    exec_text = (
        f"During the reporting week of <b>{kpis['reporting_week_label']}</b>, NexLevr Retail generated "
        f"<b>${kpis['total_revenue']:,.2f}</b> in realized net revenue across <b>{kpis['total_orders']}</b> "
        f"completed orders (<b>{kpis['total_quantity_sold']}</b> units sold), with an Average Order Value of "
        f"<b>${kpis['average_order_value']:,.2f}</b>. Compared to the prior week ({prev_rev_str}), "
        f"week-over-week revenue change was <b>{wow_str}</b>. Top performance was led by "
        f"<b>{kpis['best_selling_product']['product_name'] or 'N/A'}</b> (units sold), "
        f"<b>{kpis['best_performing_category']['product_category'] or 'N/A'}</b> (category revenue), and "
        f"the <b>{kpis['best_performing_region']['region'] or 'N/A'}</b> region."
    )
    story.append(Paragraph(exec_text, body_style))

    # 5. KPI Summary Table
    story.append(Paragraph("2. Key Performance Indicators (KPI Summary)", heading_style))
    prev_orders_str = (
        f"{kpis['previous_week_orders']:,}" if kpis["previous_week_orders"] is not None else "N/A"
    )
    prev_qty_str = (
        f"{kpis['previous_week_quantity']:,}" if kpis["previous_week_quantity"] is not None else "N/A"
    )
    prev_aov_str = (
        f"${kpis['previous_week_aov']:,.2f}" if kpis["previous_week_aov"] is not None else "N/A"
    )

    best_prod_label = (
        f"{kpis['best_selling_product']['product_name']} ({kpis['best_selling_product']['quantity_sold']})"
        if kpis["best_selling_product"].get("product_name")
        else "N/A"
    )
    best_cat_label = (
        f"{kpis['best_performing_category']['product_category']} (${kpis['best_performing_category']['revenue']:,.2f})"
        if kpis["best_performing_category"].get("product_category")
        else "N/A"
    )
    best_reg_label = (
        f"{kpis['best_performing_region']['region']} (${kpis['best_performing_region']['revenue']:,.2f})"
        if kpis["best_performing_region"].get("region")
        else "N/A"
    )

    kpi_rows = [
        ["Metric", "Reporting Week", "Previous Week", "WoW Change"],
        ["Realized Net Revenue", f"${kpis['total_revenue']:,.2f}", prev_rev_str, _fmt_wow(kpis["wow_revenue_growth_pct"])],
        ["Completed Orders", f"{kpis['total_orders']:,}", prev_orders_str, _fmt_wow(kpis["wow_orders_growth_pct"])],
        ["Total Quantity Sold", f"{kpis['total_quantity_sold']:,}", prev_qty_str, _fmt_wow(kpis["wow_quantity_growth_pct"])],
        ["Average Order Value (AOV)", f"${kpis['average_order_value']:,.2f}", prev_aov_str, _fmt_wow(kpis["wow_aov_growth_pct"])],
        ["Active Known Customers", f"{kpis['total_customers']:,}", "-", "-"],
        ["Gross Orders (incl. Cancelled/Returned)", f"{kpis['gross_orders']:,}", "-", "-"],
        ["Cancellation Rate / Return Rate", f"{kpis['cancellation_rate_pct']:.1f}% / {kpis['return_rate_pct']:.1f}%", "-", "-"],
        ["Best-Selling Product (Units)", best_prod_label, "-", "-"],
        ["Top-Performing Category", best_cat_label, "-", "-"],
        ["Best-Performing Region", best_reg_label, "-", "-"],
    ]
    kpi_table = Table(kpi_rows, colWidths=[2.55 * inch, 2.05 * inch, 1.35 * inch, 1.15 * inch])
    kpi_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(NAVY_HEX)),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor(LIGHT_BG_HEX)]),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                ("ALIGN", (1, 1), (-1, -1), "RIGHT"),
                ("ALIGN", (0, 0), (0, -1), "LEFT"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.append(kpi_table)

    with tempfile.TemporaryDirectory() as tmp_dir_str:
        tmp_dir = Path(tmp_dir_str)
        chart_paths = _create_report_charts(context, tmp_dir)

        # 6. Weekly Sales Performance
        story.append(Paragraph("3. Weekly Sales Performance", heading_style))
        if "weekly_trend" in chart_paths:
            story.append(Image(str(chart_paths["weekly_trend"]), width=6.9 * inch, height=2.55 * inch))
            story.append(Spacer(1, 6))

        daily_df = context["daily_week_df"]
        if not daily_df.empty:
            daily_rows = [["Order Date", "Completed Orders", "Gross Orders", "Units Sold", "Net Revenue", "AOV"]]
            for _, row in daily_df.iterrows():
                daily_rows.append(
                    [
                        row["order_date"].strftime("%Y-%m-%d"),
                        f"{int(row['completed_orders']):,}",
                        f"{int(row['gross_orders']):,}",
                        f"{int(row['quantity_sold']):,}",
                        f"${float(row['total_revenue']):,.2f}",
                        f"${float(row['average_order_value']):,.2f}",
                    ]
                )
            daily_table = Table(
                daily_rows,
                colWidths=[1.35 * inch, 1.15 * inch, 1.05 * inch, 1.0 * inch, 1.35 * inch, 1.2 * inch],
            )
            daily_table.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(TEAL_HEX)),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                        ("FONTSIZE", (0, 0), (-1, -1), 8),
                        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor(LIGHT_BG_HEX)]),
                        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                        ("ALIGN", (1, 1), (-1, -1), "RIGHT"),
                        ("TOPPADDING", (0, 0), (-1, -1), 3.5),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
                    ]
                )
            )
            story.append(daily_table)

        # 7 & 8. Product & Regional Analysis
        story.append(Paragraph("4. Product & Regional Performance Charts", heading_style))
        if "category_region" in chart_paths:
            story.append(Image(str(chart_paths["category_region"]), width=6.9 * inch, height=2.55 * inch))

        story.append(Paragraph("5. Top Products (Reporting Week)", heading_style))
        top_products = context["product_week_df"].head(8)
        if not top_products.empty:
            prod_rows = [["Product Name", "Category", "Orders", "Units", "Net Revenue", "Share %"]]
            for _, row in top_products.iterrows():
                prod_rows.append(
                    [
                        str(row["product_name"]),
                        str(row["product_category"]),
                        f"{int(row['completed_orders']):,}",
                        f"{int(row['quantity_sold']):,}",
                        f"${float(row['total_revenue']):,.2f}",
                        f"{float(row['revenue_share_pct']):.1f}%",
                    ]
                )
            prod_table = Table(
                prod_rows,
                colWidths=[2.35 * inch, 1.45 * inch, 0.7 * inch, 0.65 * inch, 1.15 * inch, 0.8 * inch],
            )
            prod_table.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(NAVY_HEX)),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                        ("FONTSIZE", (0, 0), (-1, -1), 8),
                        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor(LIGHT_BG_HEX)]),
                        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                        ("ALIGN", (2, 1), (-1, -1), "RIGHT"),
                        ("TOPPADDING", (0, 0), (-1, -1), 3.5),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
                    ]
                )
            )
            story.append(prod_table)

        story.append(Paragraph("6. Regional Breakdown (Reporting Week)", heading_style))
        reg_df = context["region_week_df"]
        if not reg_df.empty:
            reg_rows = [["Region", "Completed Orders", "Gross Orders", "Units", "Net Revenue", "AOV", "Share %"]]
            for _, row in reg_df.iterrows():
                reg_rows.append(
                    [
                        str(row["region"]),
                        f"{int(row['completed_orders']):,}",
                        f"{int(row['gross_orders']):,}",
                        f"{int(row['quantity_sold']):,}",
                        f"${float(row['total_revenue']):,.2f}",
                        f"${float(row['average_order_value']):,.2f}",
                        f"{float(row['revenue_share_pct']):.1f}%",
                    ]
                )
            reg_table = Table(
                reg_rows,
                colWidths=[1.1 * inch, 1.1 * inch, 0.95 * inch, 0.75 * inch, 1.2 * inch, 1.05 * inch, 0.95 * inch],
            )
            reg_table.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(TEAL_HEX)),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                        ("FONTSIZE", (0, 0), (-1, -1), 8),
                        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor(LIGHT_BG_HEX)]),
                        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                        ("ALIGN", (1, 1), (-1, -1), "RIGHT"),
                        ("TOPPADDING", (0, 0), (-1, -1), 3.5),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
                    ]
                )
            )
            story.append(reg_table)

        # 9. Automated Business Insights
        story.append(Paragraph("7. Automated Business Insights", heading_style))
        for insight in context["insights"]:
            story.append(Paragraph(f"&bull; {insight}", body_style))

        # 10. Footer Timestamp
        story.append(Spacer(1, 10))
        story.append(HRFlowable(width="100%", thickness=0.6, color=colors.HexColor("#CBD5E1"), spaceAfter=4))
        story.append(
            Paragraph(
                f"NEXLEVR Automated Weekly Reporting Pipeline | Report Timestamp: {generated_ts} | Source: sales_cleaned.csv",
                footer_style,
            )
        )

        doc.build(story)

    return output_pdf_path


def generate_weekly_reports(
    df: pd.DataFrame | None = None,
    reporting_week_start: pd.Timestamp | str | None = None,
    reports_dir: str | Path = DEFAULT_REPORTS_DIR,
    baseline_df: pd.DataFrame | None = None,
    if_exists: str = "version",
) -> dict[str, Any]:
    """Generate weekly PDF and structured CSV exports in `reports/pdf` and `reports/csv`.

    Args:
        df: Cleaned sales DataFrame (loaded from `DEFAULT_CLEANED_PATH` if None).
        reporting_week_start: Monday date of the target reporting week.
        reports_dir: Root reports directory (`pdf/` and `csv/` created inside).
        baseline_df: Optional broader DataFrame for previous-week WoW lookup.
        if_exists: `"version"` (default) appends `_v2`, `_v3` to never overwrite prior
            reports; `"skip"` returns existing paths without duplicating files.

    Returns:
        Dictionary containing `context`, `pdf_path`, `csv_paths`, and `skipped`.
    """
    if if_exists not in {"version", "skip"}:
        raise ValueError(f"Unsupported if_exists mode '{if_exists}'. Use 'version' or 'skip'.")

    source_df = load_cleaned_data(DEFAULT_CLEANED_PATH) if df is None else df
    context = prepare_weekly_report_context(
        source_df,
        reporting_week_start=reporting_week_start,
        baseline_df=baseline_df,
    )

    out_dir = Path(reports_dir)
    pdf_dir = out_dir / "pdf"
    csv_dir = out_dir / "csv"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    csv_dir.mkdir(parents=True, exist_ok=True)

    week_tag = context["week_start_str"]
    base_pdf = pdf_dir / f"weekly_report_{week_tag}.pdf"
    base_csvs = {
        "kpi_summary": csv_dir / f"weekly_kpi_{week_tag}.csv",
        "product_analysis": csv_dir / f"weekly_product_analysis_{week_tag}.csv",
        "region_analysis": csv_dir / f"weekly_region_analysis_{week_tag}.csv",
        "weekly_sales_data": csv_dir / f"weekly_sales_data_{week_tag}.csv",
    }

    if if_exists == "skip" and base_pdf.exists() and all(p.exists() for p in base_csvs.values()):
        return {
            "context": context,
            "pdf_path": base_pdf,
            "csv_paths": base_csvs,
            "skipped": True,
        }

    pdf_path = resolve_non_overwriting_path(base_pdf)
    _build_pdf_document(context, pdf_path)

    csv_targets = {key: resolve_non_overwriting_path(path) for key, path in base_csvs.items()}
    context["kpi_summary_df"].to_csv(csv_targets["kpi_summary"], index=False, encoding="utf-8")
    context["product_week_df"].to_csv(csv_targets["product_analysis"], index=False, encoding="utf-8")
    context["region_week_df"].to_csv(csv_targets["region_analysis"], index=False, encoding="utf-8")
    context["weekly_sales_df"].to_csv(csv_targets["weekly_sales_data"], index=False, encoding="utf-8")

    return {
        "context": context,
        "pdf_path": pdf_path,
        "csv_paths": csv_targets,
        "skipped": False,
    }


def validate_generated_reports(report_result: dict[str, Any]) -> None:
    """Verify generated PDF and CSV report artifacts exist, parse cleanly, and reconcile."""
    pdf_path = Path(report_result["pdf_path"])
    if not pdf_path.exists() or pdf_path.stat().st_size == 0:
        raise ValueError(f"Generated PDF report is missing or empty: {pdf_path}")

    reader = PdfReader(str(pdf_path))
    if len(reader.pages) < 1:
        raise ValueError(f"Generated PDF report contains 0 pages: {pdf_path}")

    pdf_text = "\n".join(page.extract_text() or "" for page in reader.pages)
    expected_period = report_result["context"]["kpis"]["reporting_week_label"]
    if expected_period not in pdf_text:
        raise ValueError(
            f"Generated PDF at '{pdf_path}' is missing expected reporting period '{expected_period}'."
        )

    expected_rev = float(report_result["context"]["kpis"]["total_revenue"])
    for label, csv_path_raw in report_result["csv_paths"].items():
        csv_path = Path(csv_path_raw)
        if not csv_path.exists() or csv_path.stat().st_size == 0:
            raise ValueError(f"Generated CSV ({label}) is missing or empty: {csv_path}")
        loaded = pd.read_csv(csv_path)
        if loaded.empty:
            raise ValueError(f"Generated CSV ({label}) has 0 data rows: {csv_path}")
        if label == "kpi_summary":
            csv_rev = round(float(loaded.loc[0, "total_revenue"]), 2)
            if abs(csv_rev - expected_rev) > 0.01:
                raise ValueError(
                    f"KPI summary CSV revenue ({csv_rev}) mismatches report context ({expected_rev})."
                )


def build_static_dashboard(
    df: pd.DataFrame,
    report_result: dict[str, Any],
    site_dir: str | Path = PROJECT_ROOT / "site",
) -> Path:
    """Build a static HTML dashboard in `site/` for GitHub Pages weekly publishing."""
    from src.analysis import get_top_products

    out_site = Path(site_dir)
    out_reports = out_site / "reports"
    out_site.mkdir(parents=True, exist_ok=True)
    out_reports.mkdir(parents=True, exist_ok=True)

    # Copy generated PDF and CSV files into site/reports/ for direct download
    copied_links: dict[str, str] = {}
    pdf_src = Path(report_result["pdf_path"])
    pdf_dest = out_reports / pdf_src.name
    shutil.copy2(pdf_src, pdf_dest)
    copied_links["pdf"] = f"reports/{pdf_dest.name}"

    for key, src_raw in report_result["csv_paths"].items():
        csv_src = Path(src_raw)
        csv_dest = out_reports / csv_src.name
        shutil.copy2(csv_src, csv_dest)
        copied_links[key] = f"reports/{csv_dest.name}"

    # Full-dataset KPIs and tables for the interactive HTML dashboard
    overall_kpis = calculate_kpis(
        df,
        reference_week_start=report_result["context"]["week_start"],
        baseline_df=df,
    )
    daily_df = analyze_daily_sales(df)
    weekly_df = analyze_weekly_sales(df)
    product_df = analyze_products(df)
    category_df = analyze_categories(df)
    region_df = analyze_regions(df)
    insights = generate_business_insights(
        kpis=overall_kpis,
        weekly_df=weekly_df,
        product_df=product_df,
        category_df=category_df,
        region_df=region_df,
    )

    def _fig_div(fig, include_js: str | bool = False) -> str:
        fig.update_layout(
            template="plotly_white",
            height=340,
            margin=dict(l=20, r=20, t=46, b=30),
            font=dict(color="#1E293B"),
        )
        return fig.to_html(full_html=False, include_plotlyjs=include_js)

    fig_weekly = px.bar(
        weekly_df,
        x="week_label",
        y="total_revenue",
        title="Weekly Realized Revenue (Monday–Sunday)",
        labels={"week_label": "Reporting Week", "total_revenue": "Revenue ($)"},
        color_discrete_sequence=[TEAL_HEX],
    )
    fig_weekly.update_xaxes(tickangle=-35)

    fig_daily = px.line(
        daily_df,
        x="order_date",
        y="total_revenue",
        markers=True,
        title="Daily Realized Revenue Trend",
        labels={"order_date": "Order Date", "total_revenue": "Revenue ($)"},
        color_discrete_sequence=[NAVY_HEX],
    )

    top5_rev = get_top_products(product_df, by="total_revenue", n=5).sort_values("total_revenue")
    fig_products = px.bar(
        top5_rev,
        x="total_revenue",
        y="product_name",
        orientation="h",
        title="Top 5 Products by Revenue",
        labels={"total_revenue": "Revenue ($)", "product_name": ""},
        color_discrete_sequence=[NAVY_HEX],
    )

    cat_sorted = category_df.sort_values("total_revenue", ascending=True)
    fig_categories = px.bar(
        cat_sorted,
        x="total_revenue",
        y="product_category",
        orientation="h",
        title="Category-Wise Revenue",
        labels={"total_revenue": "Revenue ($)", "product_category": ""},
        color_discrete_sequence=["#2563EB"],
    )

    fig_regions = px.bar(
        region_df,
        x="region",
        y="total_revenue",
        title="Regional Revenue Breakdown",
        labels={"region": "Region", "total_revenue": "Revenue ($)"},
        color_discrete_sequence=[TEAL_HEX],
    )

    week_kpis = report_result["context"]["kpis"]
    wow_str = (
        f"{week_kpis['wow_revenue_growth_pct']:+.2f}%"
        if week_kpis["wow_revenue_growth_pct"] is not None
        else "N/A"
    )
    generated_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    insight_items = "".join(f"<li>{html.escape(line)}</li>" for line in insights)
    prod_rows_html = "".join(
        f"<tr><td>{html.escape(str(r['product_name']))}</td>"
        f"<td>{html.escape(str(r['product_category']))}</td>"
        f"<td class='num'>{int(r['completed_orders']):,}</td>"
        f"<td class='num'>{int(r['quantity_sold']):,}</td>"
        f"<td class='num'>${float(r['total_revenue']):,.2f}</td>"
        f"<td class='num'>{float(r['revenue_share_pct']):.1f}%</td></tr>"
        for _, r in product_df.head(10).iterrows()
    )
    reg_rows_html = "".join(
        f"<tr><td>{html.escape(str(r['region']))}</td>"
        f"<td class='num'>{int(r['completed_orders']):,}</td>"
        f"<td class='num'>{int(r['gross_orders']):,}</td>"
        f"<td class='num'>{int(r['quantity_sold']):,}</td>"
        f"<td class='num'>${float(r['total_revenue']):,.2f}</td>"
        f"<td class='num'>{float(r['revenue_share_pct']):.1f}%</td></tr>"
        for _, r in region_df.iterrows()
    )

    html_content = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>NEXLEVR | Automated Business Intelligence & Weekly Reporting</title>
  <style>
    :root {{
      --navy: #0F2942;
      --teal: #0D9488;
      --slate: #475569;
      --bg: #F8FAFC;
      --border: #E2E8F0;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: var(--bg);
      color: #1E293B;
      line-height: 1.5;
    }}
    .container {{ max-width: 1240px; margin: 0 auto; padding: 24px 20px 48px; }}
    .header {{
      background: #fff;
      border: 1px solid var(--border);
      border-left: 6px solid var(--teal);
      border-radius: 10px;
      padding: 20px 24px;
      margin-bottom: 20px;
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
    }}
    .brand {{ font-size: 12px; font-weight: 700; letter-spacing: 0.12em; color: var(--teal); }}
    h1 {{ margin: 4px 0; font-size: 26px; color: var(--navy); }}
    .subtitle {{ color: var(--slate); font-size: 14px; margin: 0; }}
    .badge {{
      background: #F1F5F9;
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 10px 14px;
      font-size: 13px;
      color: var(--navy);
    }}
    .kpis {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
      gap: 14px;
      margin-bottom: 20px;
    }}
    .card {{
      background: #fff;
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 16px 18px;
      box-shadow: 0 1px 2px rgba(15, 41, 66, 0.04);
    }}
    .card-label {{ font-size: 12px; text-transform: uppercase; letter-spacing: 0.05em; color: var(--slate); }}
    .card-value {{ font-size: 26px; font-weight: 700; color: var(--navy); margin-top: 6px; }}
    .card-sub {{ font-size: 12px; color: var(--teal); margin-top: 4px; }}
    .grid-2 {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(460px, 1fr)); gap: 16px; margin-bottom: 18px; }}
    .section-title {{ font-size: 17px; color: var(--navy); margin: 0 0 10px; }}
    .downloads {{ display: flex; flex-wrap: wrap; gap: 10px; margin-top: 10px; }}
    .btn {{
      display: inline-block;
      padding: 9px 14px;
      border-radius: 6px;
      text-decoration: none;
      font-size: 13px;
      font-weight: 600;
      border: 1px solid var(--navy);
      color: var(--navy);
      background: #fff;
    }}
    .btn-primary {{ background: var(--teal); border-color: var(--teal); color: #fff; }}
    ul.insights {{ margin: 8px 0 0; padding-left: 20px; }}
    ul.insights li {{ margin-bottom: 6px; }}
    table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
    th, td {{ padding: 8px 10px; border-bottom: 1px solid var(--border); text-align: left; }}
    th {{ background: #F1F5F9; color: var(--navy); font-weight: 600; }}
    td.num, th.num {{ text-align: right; }}
    .footer {{ margin-top: 28px; font-size: 12px; color: var(--slate); text-align: center; }}
  </style>
</head>
<body>
  <div class="container">
    <header class="header">
      <div>
        <div class="brand">NEXLEVR</div>
        <h1>Automated Business Intelligence &amp; Weekly Reporting</h1>
        <p class="subtitle">Live GitHub Pages dashboard refreshed automatically from the weekly Python pipeline</p>
      </div>
      <div class="badge">
        <div><strong>Reporting Week:</strong> {html.escape(str(week_kpis['reporting_week_label']))}</div>
        <div><strong>Refreshed:</strong> {html.escape(generated_utc)}</div>
      </div>
    </header>

    <section class="kpis">
      <div class="card">
        <div class="card-label">Total Revenue (All Weeks)</div>
        <div class="card-value">${overall_kpis['total_revenue']:,.2f}</div>
        <div class="card-sub">Completed orders only</div>
      </div>
      <div class="card">
        <div class="card-label">Completed Orders</div>
        <div class="card-value">{overall_kpis['total_orders']:,}</div>
        <div class="card-sub">{overall_kpis['gross_orders']:,} gross orders</div>
      </div>
      <div class="card">
        <div class="card-label">Total Quantity Sold</div>
        <div class="card-value">{overall_kpis['total_quantity_sold']:,}</div>
        <div class="card-sub">{overall_kpis['total_customers']:,} active known customers</div>
      </div>
      <div class="card">
        <div class="card-label">Average Order Value</div>
        <div class="card-value">${overall_kpis['average_order_value']:,.2f}</div>
        <div class="card-sub">Across {overall_kpis['period_start']} to {overall_kpis['period_end']}</div>
      </div>
      <div class="card">
        <div class="card-label">Reporting Week Revenue</div>
        <div class="card-value">${week_kpis['total_revenue']:,.2f}</div>
        <div class="card-sub">WoW Change: {html.escape(wow_str)} ({week_kpis['total_orders']:,} orders)</div>
      </div>
    </section>

    <section class="card" style="margin-bottom: 18px;">
      <h2 class="section-title">Weekly Executive Downloads ({html.escape(str(week_kpis['reporting_week_label']))})</h2>
      <div class="downloads">
        <a class="btn btn-primary" href="{html.escape(copied_links['pdf'])}" download>Download Weekly PDF Report</a>
        <a class="btn" href="{html.escape(copied_links['kpi_summary'])}" download>KPI Summary CSV</a>
        <a class="btn" href="{html.escape(copied_links['product_analysis'])}" download>Product Analysis CSV</a>
        <a class="btn" href="{html.escape(copied_links['region_analysis'])}" download>Regional Analysis CSV</a>
        <a class="btn" href="{html.escape(copied_links['weekly_sales_data'])}" download>Weekly Sales CSV</a>
      </div>
    </section>

    <section class="grid-2">
      <div class="card">{_fig_div(fig_weekly, include_js="cdn")}</div>
      <div class="card">{_fig_div(fig_daily, include_js=False)}</div>
    </section>

    <section class="grid-2">
      <div class="card">{_fig_div(fig_products, include_js=False)}</div>
      <div class="card">{_fig_div(fig_categories, include_js=False)}</div>
    </section>

    <section class="grid-2">
      <div class="card">{_fig_div(fig_regions, include_js=False)}</div>
      <div class="card">
        <h2 class="section-title">Automated Business Insights</h2>
        <ul class="insights">{insight_items}</ul>
      </div>
    </section>

    <section class="grid-2">
      <div class="card">
        <h2 class="section-title">Top 10 Products Performance</h2>
        <table>
          <thead><tr><th>Product</th><th>Category</th><th class="num">Orders</th><th class="num">Units</th><th class="num">Revenue</th><th class="num">Share</th></tr></thead>
          <tbody>{prod_rows_html}</tbody>
        </table>
      </div>
      <div class="card">
        <h2 class="section-title">Regional Sales Summary</h2>
        <table>
          <thead><tr><th>Region</th><th class="num">Completed</th><th class="num">Gross</th><th class="num">Units</th><th class="num">Revenue</th><th class="num">Share</th></tr></thead>
          <tbody>{reg_rows_html}</tbody>
        </table>
      </div>
    </section>

    <footer class="footer">
      NEXLEVR – Automated Weekly Business Reporting Pipeline | Built from validated dataset sales_cleaned.csv
    </footer>
  </div>
</body>
</html>
"""
    index_path = out_site / "index.html"
    index_path.write_text(html_content, encoding="utf-8")
    return index_path


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate a weekly business PDF report and CSV exports for Nexlevr_1."
    )
    parser.add_argument(
        "--week-start",
        type=str,
        default=None,
        help="Reporting week Monday date (YYYY-MM-DD). Defaults to the latest available week.",
    )
    parser.add_argument(
        "--reports-dir",
        type=Path,
        default=DEFAULT_REPORTS_DIR,
        help=f"Output directory for generated reports (default: {DEFAULT_REPORTS_DIR})",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = _parse_args()
    result = generate_weekly_reports(
        reporting_week_start=args.week_start,
        reports_dir=args.reports_dir,
    )
    print("=" * 70)
    print("DAY 5: WEEKLY REPORT GENERATION COMPLETE")
    print("=" * 70)
    print(f"Reporting Week : {result['context']['kpis']['reporting_week_label']}")
    print(f"PDF Report     : {result['pdf_path']}")
    for label, path in result["csv_paths"].items():
        print(f"CSV ({label:<17}): {path}")
