"""Rule-based business insight generation module for Nexlevr_1.

Produces factual, human-readable analytical insights strictly derived from
calculated KPIs, time-series performance, product rankings, and regional tables.
"""

from __future__ import annotations

from typing import Any
import pandas as pd


def generate_business_insights(
    kpis: dict[str, Any],
    weekly_df: pd.DataFrame | None = None,
    product_df: pd.DataFrame | None = None,
    category_df: pd.DataFrame | None = None,
    region_df: pd.DataFrame | None = None,
) -> list[str]:
    """Generate grounded, rule-based business insights from calculated metrics.

    Args:
        kpis: Output dictionary from `src.kpi.calculate_kpis`.
        weekly_df: Optional weekly breakdown DataFrame.
        product_df: Optional product performance DataFrame.
        category_df: Optional category performance DataFrame.
        region_df: Optional regional performance DataFrame.

    Returns:
        Ordered list of concise, data-backed insight statements.
    """
    insights: list[str] = []

    if kpis.get("gross_orders", 0) == 0:
        return ["No order records match the selected filters or reporting period."]

    if kpis.get("total_orders", 0) == 0:
        return [
            f"There are {kpis['gross_orders']} non-completed orders "
            f"({kpis['cancelled_orders']} Cancelled, {kpis['returned_orders']} Returned) "
            "and $0.00 in realized net revenue for the selected scope."
        ]

    # 1. Overall revenue, order volume, and AOV summary
    insights.append(
        f"Realized net revenue reached ${kpis['total_revenue']:,.2f} across "
        f"{kpis['total_orders']:,} completed orders ({kpis['total_quantity_sold']:,} units sold), "
        f"yielding an Average Order Value (AOV) of ${kpis['average_order_value']:,.2f}."
    )

    # 2. Week-over-week performance comparison
    wow_pct = kpis.get("wow_revenue_growth_pct")
    curr_week_rev = kpis.get("weekly_revenue", 0.0)
    prev_week_rev = kpis.get("previous_week_revenue")
    curr_week_label = kpis.get("reporting_week_label")

    if curr_week_label:
        if wow_pct is not None and prev_week_rev is not None:
            direction = "increased" if wow_pct > 0 else ("decreased" if wow_pct < 0 else "remained flat")
            if wow_pct == 0:
                insights.append(
                    f"Reporting week ({curr_week_label}) revenue remained flat at "
                    f"${curr_week_rev:,.2f} compared to the previous week (${prev_week_rev:,.2f})."
                )
            else:
                insights.append(
                    f"Reporting week ({curr_week_label}) revenue {direction} by "
                    f"{abs(wow_pct):.2f}% (${curr_week_rev:,.2f} vs. ${prev_week_rev:,.2f} in the previous week)."
                )
        elif kpis.get("has_previous_week") and prev_week_rev == 0:
            insights.append(
                f"Reporting week ({curr_week_label}) generated ${curr_week_rev:,.2f}; "
                "week-over-week percentage change is N/A because the previous week had $0.00 realized revenue."
            )
        else:
            insights.append(
                f"Reporting week ({curr_week_label}) generated ${curr_week_rev:,.2f} across "
                f"{kpis.get('weekly_order_count', 0):,} completed orders (no prior-week baseline available for comparison)."
            )

    # 3. Best-selling & highest-revenue product insight
    best_prod = kpis.get("best_selling_product", {})
    top_rev_prod = kpis.get("top_revenue_product", {})
    if best_prod.get("product_name"):
        if top_rev_prod.get("product_name") == best_prod["product_name"]:
            insights.append(
                f"{best_prod['product_name']} led both unit demand ({best_prod['quantity_sold']:,} units) "
                f"and revenue (${best_prod['revenue']:,.2f})."
            )
        else:
            insights.append(
                f"{best_prod['product_name']} was the best-selling product by volume "
                f"({best_prod['quantity_sold']:,} units), while {top_rev_prod['product_name']} "
                f"generated the highest product revenue (${top_rev_prod['revenue']:,.2f})."
            )

    # 4. Category performance spread
    best_cat = kpis.get("best_performing_category", {})
    low_cat = kpis.get("lowest_performing_category", {})
    if best_cat.get("product_category"):
        if (
            low_cat.get("product_category")
            and low_cat["product_category"] != best_cat["product_category"]
        ):
            insights.append(
                f"{best_cat['product_category']} was the top-performing category at "
                f"${best_cat['revenue']:,.2f} ({best_cat['share_pct']:.1f}% of revenue, "
                f"{best_cat['quantity_sold']:,} units), whereas {low_cat['product_category']} "
                f"contributed the lowest share at ${low_cat['revenue']:,.2f} ({low_cat['share_pct']:.1f}%)."
            )
        else:
            insights.append(
                f"{best_cat['product_category']} accounted for ${best_cat['revenue']:,.2f} "
                f"({best_cat['share_pct']:.1f}% of revenue)."
            )

    # 5. Regional performance spread
    best_reg = kpis.get("best_performing_region", {})
    low_reg = kpis.get("lowest_performing_region", {})
    if best_reg.get("region"):
        if low_reg.get("region") and low_reg["region"] != best_reg["region"]:
            insights.append(
                f"The {best_reg['region']} region contributed the largest share of sales at "
                f"${best_reg['revenue']:,.2f} ({best_reg['share_pct']:.1f}%), compared to "
                f"${low_reg['revenue']:,.2f} ({low_reg['share_pct']:.1f}%) in {low_reg['region']}."
            )
        else:
            insights.append(
                f"The {best_reg['region']} region generated ${best_reg['revenue']:,.2f} "
                f"({best_reg['share_pct']:.1f}% of sales)."
            )

    # 6. Peak week highlight when multiple weeks are analyzed
    if weekly_df is not None and len(weekly_df) > 1:
        active_weeks = weekly_df.loc[weekly_df["total_revenue"] > 0]
        if not active_weeks.empty:
            peak_week = active_weeks.sort_values("total_revenue", ascending=False).iloc[0]
            insights.append(
                f"Peak weekly performance occurred during {peak_week['week_label']} with "
                f"${float(peak_week['total_revenue']):,.2f} across "
                f"{int(peak_week['completed_orders']):,} completed orders."
            )

    # 7. Operational cancellation and return observation
    cancel_rate = kpis.get("cancellation_rate_pct", 0.0)
    return_rate = kpis.get("return_rate_pct", 0.0)
    if kpis.get("cancelled_orders", 0) > 0 or kpis.get("returned_orders", 0) > 0:
        insights.append(
            f"Operational fulfillment rates across {kpis['gross_orders']:,} gross orders: "
            f"{cancel_rate:.1f}% cancelled ({kpis['cancelled_orders']:,}) and "
            f"{return_rate:.1f}% returned ({kpis['returned_orders']:,})."
        )

    # 8. Optional regional/product edge insight if a region has notably high return rate
    if region_df is not None and not region_df.empty and "return_rate_pct" in region_df.columns:
        valid_reg = region_df.loc[region_df["gross_orders"] >= 5]
        if not valid_reg.empty:
            highest_ret_reg = valid_reg.sort_values("return_rate_pct", ascending=False).iloc[0]
            if float(highest_ret_reg["return_rate_pct"]) >= 8.0:
                insights.append(
                    f"Regional watchpoint: {highest_ret_reg['region']} recorded the highest "
                    f"return rate at {float(highest_ret_reg['return_rate_pct']):.1f}%."
                )

    return insights
