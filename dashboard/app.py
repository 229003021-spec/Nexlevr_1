"""Interactive Business Intelligence & Weekly Reporting Dashboard (Day 4 & Day 5).

Run from the repository root with:
    streamlit run dashboard/app.py
"""

from __future__ import annotations

from pathlib import Path
import sys

# Ensure repository root is importable regardless of launch working directory
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.analysis import (
    DEFAULT_CLEANED_PATH,
    analyze_categories,
    analyze_daily_sales,
    analyze_monthly_sales,
    analyze_products,
    analyze_regions,
    analyze_weekly_sales,
    get_top_products,
    load_cleaned_data,
)
from src.insights import generate_business_insights
from src.kpi import calculate_kpis
from src.report_generator import (
    DEFAULT_REPORTS_DIR,
    generate_weekly_reports,
    get_available_weeks,
    prepare_weekly_report_context,
)


# Corporate Palette
NAVY = "#0F2942"
TEAL = "#0D9488"
BLUE = "#2563EB"
SLATE = "#475569"
AMBER = "#D97706"
CARD_BORDER = "#E2E8F0"


st.set_page_config(
    page_title="NEXLEVR | Business Intelligence & Weekly Reporting",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    f"""
    <style>
        .nexlevr-header {{
            padding: 0.75rem 1.1rem;
            border-left: 5px solid {TEAL};
            background: linear-gradient(90deg, #F8FAFC 0%, #FFFFFF 100%);
            border-radius: 6px;
            margin-bottom: 1rem;
            border-top: 1px solid {CARD_BORDER};
            border-right: 1px solid {CARD_BORDER};
            border-bottom: 1px solid {CARD_BORDER};
        }}
        .nexlevr-brand {{
            font-size: 0.85rem;
            font-weight: 700;
            letter-spacing: 0.12em;
            color: {TEAL};
            margin-bottom: 0.15rem;
        }}
        .nexlevr-title {{
            font-size: 1.65rem;
            font-weight: 700;
            color: {NAVY};
            margin: 0;
        }}
        .nexlevr-subtitle {{
            font-size: 0.92rem;
            color: {SLATE};
            margin-top: 0.2rem;
        }}
        div[data-testid="stMetric"] {{
            background-color: #FFFFFF;
            border: 1px solid {CARD_BORDER};
            border-radius: 8px;
            padding: 0.85rem 1rem;
            box-shadow: 0 1px 2px rgba(15, 41, 66, 0.04);
        }}
        .insight-card {{
            background-color: #F8FAFC;
            border-left: 4px solid {NAVY};
            padding: 0.65rem 0.9rem;
            margin-bottom: 0.5rem;
            border-radius: 0 6px 6px 0;
            font-size: 0.94rem;
            color: #1E293B;
        }}
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_data(show_spinner=False)
def _load_cached_sales(path_str: str, file_mtime: float) -> pd.DataFrame:
    """Load cleaned dataset cached by path and modification timestamp."""
    _ = file_mtime
    return load_cleaned_data(path_str)


def _format_wow_delta(pct: float | None, suffix: str = "vs prior week") -> str | None:
    if pct is None:
        return None
    sign = "+" if pct > 0 else ""
    return f"{sign}{pct:.2f}% {suffix}"


def _style_plotly_fig(fig: go.Figure, title: str, height: int = 360) -> go.Figure:
    fig.update_layout(
        title=dict(text=title, font=dict(size=15, color=NAVY)),
        template="plotly_white",
        height=height,
        margin=dict(l=20, r=20, t=50, b=30),
        font=dict(color="#1E293B"),
        hoverlabel=dict(bgcolor="white", font_size=12),
    )
    return fig


def main() -> None:
    st.markdown(
        """
        <div class="nexlevr-header">
            <div class="nexlevr-brand">NEXLEVR</div>
            <div class="nexlevr-title">Automated Business Intelligence &amp; Weekly Reporting</div>
            <div class="nexlevr-subtitle">
                Realized revenue, product &amp; regional performance, automated insights, and executive weekly exports
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if not DEFAULT_CLEANED_PATH.exists():
        st.error(
            f"Cleaned dataset not found at `{DEFAULT_CLEANED_PATH}`.\n\n"
            "Run `python main.py` from the repository root first to extract, clean, and validate the data."
        )
        st.stop()

    try:
        raw_df = _load_cached_sales(
            str(DEFAULT_CLEANED_PATH),
            DEFAULT_CLEANED_PATH.stat().st_mtime,
        )
    except Exception as exc:
        st.error(f"Failed to load cleaned dataset: {exc}")
        st.stop()

    min_date = raw_df["order_date"].min().date()
    max_date = raw_df["order_date"].max().date()
    all_categories = sorted(raw_df["product_category"].unique().tolist())
    all_regions = sorted(raw_df["region"].unique().tolist())
    all_products = sorted(raw_df["product_name"].unique().tolist())
    all_statuses = ["Completed", "Cancelled", "Returned"]

    # Initialize session state defaults for sidebar filters
    filter_defaults = {
        "filter_date_range": (min_date, max_date),
        "filter_categories": all_categories,
        "filter_regions": all_regions,
        "filter_products": all_products,
        "filter_statuses": all_statuses,
    }
    for key, val in filter_defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val

    def reset_filters() -> None:
        for key, val in filter_defaults.items():
            st.session_state[key] = val

    # Sidebar Filters
    with st.sidebar:
        st.header("Dashboard Filters")
        st.button("Reset Filters", on_click=reset_filters, width="stretch")

        selected_dates = st.date_input(
            "Order Date Range",
            min_value=min_date,
            max_value=max_date,
            key="filter_date_range",
        )
        if isinstance(selected_dates, (tuple, list)):
            start_date = selected_dates[0]
            end_date = selected_dates[1] if len(selected_dates) > 1 else selected_dates[0]
        else:
            start_date = selected_dates
            end_date = selected_dates

        selected_categories = st.multiselect(
            "Product Category",
            options=all_categories,
            key="filter_categories",
        )
        selected_regions = st.multiselect(
            "Region",
            options=all_regions,
            key="filter_regions",
        )
        selected_products = st.multiselect(
            "Product",
            options=all_products,
            key="filter_products",
        )
        selected_statuses = st.multiselect(
            "Order Status",
            options=all_statuses,
            key="filter_statuses",
        )

        st.divider()
        st.caption(
            "**Business Rule:** Realized revenue, AOV, and net unit velocity count "
            "`Completed` orders only. `Cancelled` and `Returned` orders remain tracked for fulfillment rates."
        )

    # Apply non-date filters first so WoW comparisons have an accurate prior-week baseline
    non_date_mask = (
        raw_df["product_category"].isin(selected_categories)
        & raw_df["region"].isin(selected_regions)
        & raw_df["product_name"].isin(selected_products)
        & raw_df["order_status"].isin(selected_statuses)
    )
    non_date_filtered_df = raw_df.loc[non_date_mask].copy()

    date_mask = (
        (non_date_filtered_df["order_date"].dt.date >= start_date)
        & (non_date_filtered_df["order_date"].dt.date <= end_date)
    )
    filtered_df = non_date_filtered_df.loc[date_mask].copy()

    if filtered_df.empty:
        st.warning(
            "No records match the current filter combination. "
            "Adjust your sidebar selections or click **Reset Filters**."
        )
        st.stop()

    # Calculate KPIs & Analytical Tables using Day 3 modules
    kpis = calculate_kpis(filtered_df, baseline_df=non_date_filtered_df)
    daily_df = analyze_daily_sales(filtered_df)
    weekly_df = analyze_weekly_sales(filtered_df)
    monthly_df = analyze_monthly_sales(filtered_df)
    product_df = analyze_products(filtered_df)
    category_df = analyze_categories(filtered_df)
    region_df = analyze_regions(filtered_df)
    insights = generate_business_insights(
        kpis=kpis,
        weekly_df=weekly_df,
        product_df=product_df,
        category_df=category_df,
        region_df=region_df,
    )

    # Top KPI Strip (5 Cards)
    col1, col2, col3, col4, col5 = st.columns(5)
    with col1:
        st.metric(
            label="Total Revenue",
            value=f"${kpis['total_revenue']:,.2f}",
            delta=_format_wow_delta(kpis["wow_revenue_growth_pct"], "WoW"),
        )
    with col2:
        st.metric(
            label="Total Orders (Completed)",
            value=f"{kpis['total_orders']:,}",
            delta=_format_wow_delta(kpis["wow_orders_growth_pct"], "WoW"),
        )
    with col3:
        st.metric(
            label="Total Quantity Sold",
            value=f"{kpis['total_quantity_sold']:,}",
            delta=_format_wow_delta(kpis["wow_quantity_growth_pct"], "WoW"),
        )
    with col4:
        st.metric(
            label="Average Order Value",
            value=f"${kpis['average_order_value']:,.2f}",
            delta=_format_wow_delta(kpis["wow_aov_growth_pct"], "WoW"),
        )
    with col5:
        wow_val = kpis["wow_revenue_growth_pct"]
        wow_display = f"{wow_val:+.2f}%" if wow_val is not None else "N/A"
        wow_delta_dollars = (
            f"${kpis['wow_revenue_delta']:+,.2f} vs prior wk"
            if kpis["wow_revenue_delta"] is not None
            else "No prior-week baseline"
        )
        st.metric(
            label="WoW Revenue Growth",
            value=wow_display,
            delta=wow_delta_dollars,
        )

    st.caption(
        f"Showing **{len(filtered_df):,}** gross records ({kpis['total_orders']:,} Completed, "
        f"{kpis['cancelled_orders']:,} Cancelled, {kpis['returned_orders']:,} Returned) "
        f"from **{start_date}** to **{end_date}** | "
        f"Latest week evaluated for WoW: **{kpis['reporting_week_label']}**"
    )

    if kpis["total_orders"] == 0:
        st.info(
            "Filtered slice contains only non-completed orders (`Cancelled` or `Returned`), "
            "so realized revenue metrics are $0.00."
        )

    # Main Dashboard Navigation Tabs
    tab_sales, tab_products, tab_regions, tab_insights, tab_reports = st.tabs(
        [
            "Sales Performance",
            "Product & Category Analysis",
            "Regional Performance",
            "Business Insights & Data",
            "Weekly Report Generator",
        ]
    )

    # TAB 1: Sales Performance
    with tab_sales:
        fig_daily = px.line(
            daily_df,
            x="order_date",
            y="total_revenue",
            markers=True,
            labels={"order_date": "Order Date", "total_revenue": "Realized Revenue ($)"},
            color_discrete_sequence=[NAVY],
        )
        fig_daily.update_traces(line=dict(width=2.2), marker=dict(size=5))
        _style_plotly_fig(fig_daily, "Daily Revenue Trend", height=360)
        st.plotly_chart(fig_daily, width="stretch")

        c1, c2 = st.columns(2)
        with c1:
            fig_weekly = px.bar(
                weekly_df,
                x="week_label",
                y="total_revenue",
                text_auto="$.2s",
                labels={"week_label": "Reporting Week (Mon–Sun)", "total_revenue": "Weekly Revenue ($)"},
                color_discrete_sequence=[TEAL],
            )
            fig_weekly.update_xaxes(tickangle=-35)
            _style_plotly_fig(fig_weekly, "Weekly Revenue Trend", height=380)
            st.plotly_chart(fig_weekly, width="stretch")

        with c2:
            fig_monthly = px.bar(
                monthly_df,
                x="year_month",
                y="total_revenue",
                text_auto="$.3s",
                labels={"year_month": "Month", "total_revenue": "Monthly Revenue ($)"},
                color_discrete_sequence=[BLUE],
            )
            _style_plotly_fig(fig_monthly, "Monthly Revenue Trend", height=380)
            st.plotly_chart(fig_monthly, width="stretch")

    # TAB 2: Product & Category Analysis
    with tab_products:
        top5_rev = get_top_products(product_df, by="total_revenue", n=5).sort_values("total_revenue")
        top5_qty = get_top_products(product_df, by="quantity_sold", n=5).sort_values("quantity_sold")

        p1, p2 = st.columns(2)
        with p1:
            fig_top_rev = px.bar(
                top5_rev,
                x="total_revenue",
                y="product_name",
                orientation="h",
                text_auto="$.2s",
                labels={"total_revenue": "Net Revenue ($)", "product_name": ""},
                color_discrete_sequence=[NAVY],
            )
            _style_plotly_fig(fig_top_rev, "Top 5 Products by Revenue", height=360)
            st.plotly_chart(fig_top_rev, width="stretch")

        with p2:
            fig_top_qty = px.bar(
                top5_qty,
                x="quantity_sold",
                y="product_name",
                orientation="h",
                text_auto=True,
                labels={"quantity_sold": "Units Sold", "product_name": ""},
                color_discrete_sequence=[TEAL],
            )
            _style_plotly_fig(fig_top_qty, "Top 5 Products by Quantity Sold", height=360)
            st.plotly_chart(fig_top_qty, width="stretch")

        cat_sorted = category_df.sort_values("total_revenue", ascending=True)
        fig_cat = px.bar(
            cat_sorted,
            x="total_revenue",
            y="product_category",
            orientation="h",
            text="revenue_share_pct",
            labels={"total_revenue": "Net Revenue ($)", "product_category": "Category"},
            color_discrete_sequence=[BLUE],
        )
        fig_cat.update_traces(texttemplate="%{text:.1f}%", textposition="outside")
        _style_plotly_fig(fig_cat, "Category-Wise Revenue & Share (%)", height=360)
        st.plotly_chart(fig_cat, width="stretch")

    # TAB 3: Regional Performance
    with tab_regions:
        r1, r2 = st.columns(2)
        with r1:
            fig_reg_rev = px.bar(
                region_df,
                x="region",
                y="total_revenue",
                text_auto="$.3s",
                labels={"region": "Region", "total_revenue": "Realized Revenue ($)"},
                color_discrete_sequence=[NAVY],
            )
            _style_plotly_fig(fig_reg_rev, "Revenue by Region", height=380)
            st.plotly_chart(fig_reg_rev, width="stretch")

        with r2:
            fig_reg_orders = px.bar(
                region_df,
                x="region",
                y="completed_orders",
                text_auto=True,
                labels={"region": "Region", "completed_orders": "Completed Orders"},
                color_discrete_sequence=[TEAL],
            )
            _style_plotly_fig(fig_reg_orders, "Completed Orders by Region", height=380)
            st.plotly_chart(fig_reg_orders, width="stretch")

    # TAB 4: Business Insights & Data Tables
    with tab_insights:
        left_col, right_col = st.columns([1.35, 1])
        with left_col:
            st.subheader("Automated Business Insights")
            for item in insights:
                st.markdown(f'<div class="insight-card">{item}</div>', unsafe_allow_html=True)

        with right_col:
            st.subheader("Current Week vs. Previous Week")
            prev_rev_str = (
                f"${kpis['previous_week_revenue']:,.2f}"
                if kpis["previous_week_revenue"] is not None
                else "N/A"
            )
            prev_ord_str = (
                f"{kpis['previous_week_orders']:,}"
                if kpis["previous_week_orders"] is not None
                else "N/A"
            )
            prev_qty_str = (
                f"{kpis['previous_week_quantity']:,}"
                if kpis["previous_week_quantity"] is not None
                else "N/A"
            )
            prev_aov_str = (
                f"${kpis['previous_week_aov']:,.2f}"
                if kpis["previous_week_aov"] is not None
                else "N/A"
            )
            wow_table = pd.DataFrame(
                [
                    {
                        "Metric": "Weekly Revenue",
                        "Current Week": f"${kpis['weekly_revenue']:,.2f}",
                        "Previous Week": prev_rev_str,
                        "WoW %": f"{kpis['wow_revenue_growth_pct']:+.2f}%"
                        if kpis["wow_revenue_growth_pct"] is not None
                        else "N/A",
                    },
                    {
                        "Metric": "Completed Orders",
                        "Current Week": f"{kpis['weekly_order_count']:,}",
                        "Previous Week": prev_ord_str,
                        "WoW %": f"{kpis['wow_orders_growth_pct']:+.2f}%"
                        if kpis["wow_orders_growth_pct"] is not None
                        else "N/A",
                    },
                    {
                        "Metric": "Units Sold",
                        "Current Week": f"{kpis['weekly_quantity_sold']:,}",
                        "Previous Week": prev_qty_str,
                        "WoW %": f"{kpis['wow_quantity_growth_pct']:+.2f}%"
                        if kpis["wow_quantity_growth_pct"] is not None
                        else "N/A",
                    },
                    {
                        "Metric": "Weekly AOV",
                        "Current Week": f"${kpis['weekly_average_order_value']:,.2f}",
                        "Previous Week": prev_aov_str,
                        "WoW %": f"{kpis['wow_aov_growth_pct']:+.2f}%"
                        if kpis["wow_aov_growth_pct"] is not None
                        else "N/A",
                    },
                ]
            )
            st.caption(
                f"Comparing `{kpis['reporting_week_label']}` against `{kpis['previous_week_label']}`"
            )
            st.dataframe(wow_table, width="stretch", hide_index=True)

        st.divider()
        t1, t2 = st.columns(2)
        with t1:
            st.subheader("Product Performance Table")
            st.dataframe(product_df, width="stretch", hide_index=True)
        with t2:
            st.subheader("Regional Sales Table")
            st.dataframe(region_df, width="stretch", hide_index=True)

        st.subheader("Recent Transaction Records")
        recent_df = (
            filtered_df.sort_values(["order_date", "order_id"], ascending=[False, False])
            .head(50)
            .copy()
        )
        recent_df["order_date"] = recent_df["order_date"].dt.strftime("%Y-%m-%d")
        st.dataframe(recent_df, width="stretch", hide_index=True)

    # TAB 5: Day 5 Weekly Report Generation & Downloads
    with tab_reports:
        st.subheader("Automated Weekly Report Generation")
        st.write(
            "Select a Monday–Sunday reporting week to preview metrics, generate a formatted PDF report "
            "saved in `reports/`, and download PDF/CSV exports."
        )

        available_weeks = get_available_weeks(non_date_filtered_df)
        week_options = available_weeks["week_label"].tolist()
        selected_week_label = st.selectbox("Select Reporting Week", options=week_options, index=0)
        selected_week_row = available_weeks.loc[available_weeks["week_label"] == selected_week_label].iloc[0]
        selected_week_start = selected_week_row["week_start"]

        try:
            report_ctx = prepare_weekly_report_context(
                non_date_filtered_df,
                reporting_week_start=selected_week_start,
                baseline_df=non_date_filtered_df,
            )
        except ValueError as exc:
            st.warning(str(exc))
            st.stop()

        rk = report_ctx["kpis"]
        rc1, rc2, rc3, rc4 = st.columns(4)
        rc1.metric("Week Revenue", f"${rk['total_revenue']:,.2f}")
        rc2.metric("Week Completed Orders", f"{rk['total_orders']:,}")
        rc3.metric("Week Units Sold", f"{rk['total_quantity_sold']:,}")
        rc4.metric(
            "Week WoW Growth",
            f"{rk['wow_revenue_growth_pct']:+.2f}%"
            if rk["wow_revenue_growth_pct"] is not None
            else "N/A",
        )

        if rk["total_orders"] == 0:
            st.warning(
                "The selected reporting week contains only non-completed orders (`Cancelled`/`Returned`). "
                "Exported reports will accurately show $0.00 realized revenue."
            )

        gen_col, _ = st.columns([1, 2])
        with gen_col:
            if st.button("Generate Weekly PDF & CSV Reports", type="primary", width="stretch"):
                try:
                    generated = generate_weekly_reports(
                        df=non_date_filtered_df,
                        reporting_week_start=selected_week_start,
                        reports_dir=DEFAULT_REPORTS_DIR,
                        baseline_df=non_date_filtered_df,
                    )
                    st.session_state["last_generated_report"] = {
                        "week_label": selected_week_label,
                        "pdf_path": str(generated["pdf_path"]),
                        "csv_paths": {k: str(v) for k, v in generated["csv_paths"].items()},
                    }
                    st.success(
                        f"Generated PDF (`reports/pdf/{generated['pdf_path'].name}`) and CSV exports in `reports/csv/`."
                    )
                except Exception as exc:
                    st.error(f"Report generation failed: {exc}")

        last_gen = st.session_state.get("last_generated_report")
        if last_gen and last_gen["week_label"] == selected_week_label:
            pdf_file = Path(last_gen["pdf_path"])
            if pdf_file.exists():
                st.download_button(
                    label=f"Download Generated PDF ({pdf_file.name})",
                    data=pdf_file.read_bytes(),
                    file_name=pdf_file.name,
                    mime="application/pdf",
                )

        st.markdown("#### Direct CSV Downloads (Selected Reporting Week)")
        week_tag = report_ctx["week_start_str"]
        d1, d2, d3, d4 = st.columns(4)
        with d1:
            st.download_button(
                "Download KPI Summary CSV",
                data=report_ctx["kpi_summary_df"].to_csv(index=False).encode("utf-8"),
                file_name=f"weekly_kpi_{week_tag}.csv",
                mime="text/csv",
                width="stretch",
            )
        with d2:
            st.download_button(
                "Download Product Analysis CSV",
                data=report_ctx["product_week_df"].to_csv(index=False).encode("utf-8"),
                file_name=f"weekly_product_analysis_{week_tag}.csv",
                mime="text/csv",
                width="stretch",
            )
        with d3:
            st.download_button(
                "Download Regional Analysis CSV",
                data=report_ctx["region_week_df"].to_csv(index=False).encode("utf-8"),
                file_name=f"weekly_region_analysis_{week_tag}.csv",
                mime="text/csv",
                width="stretch",
            )
        with d4:
            st.download_button(
                "Download Weekly Sales Data CSV",
                data=report_ctx["weekly_sales_df"].to_csv(index=False).encode("utf-8"),
                file_name=f"weekly_sales_data_{week_tag}.csv",
                mime="text/csv",
                width="stretch",
            )


if __name__ == "__main__":
    main()
