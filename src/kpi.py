"""KPI calculation module for the Nexlevr_1 weekly business reporting pipeline.

Provides consistent business-rule KPI calculations on cleaned sales data:
- Realized sales metrics include only `Completed` orders (`is_revenue_valid == True`).
- `Cancelled` and `Returned` orders are tracked separately for operational rates.
- Weeks follow a strict Monday-through-Sunday calendar definition.
- Order counts deduplicate `order_id` via `nunique()` to prevent double-counting.
"""

from __future__ import annotations

from typing import Any
import numpy as np
import pandas as pd


def add_time_dimensions(df: pd.DataFrame) -> pd.DataFrame:
    """Return a copy of `df` enriched with Monday-Sunday week and month columns."""
    out = df.copy()
    out["order_date"] = pd.to_datetime(out["order_date"])

    # Monday = 0 ... Sunday = 6 -> subtract weekday days to get week_start (Monday)
    week_start = (out["order_date"] - pd.to_timedelta(out["order_date"].dt.weekday, unit="D")).dt.normalize()
    week_end = week_start + pd.Timedelta(days=6)

    out["week_start"] = week_start
    out["week_end"] = week_end
    out["week_label"] = (
        week_start.dt.strftime("%Y-%m-%d") + " to " + week_end.dt.strftime("%Y-%m-%d")
    )
    out["year_month"] = out["order_date"].dt.to_period("M").astype(str)
    return out


def get_completed_orders(df: pd.DataFrame) -> pd.DataFrame:
    """Return only Completed orders eligible for realized revenue and demand KPIs."""
    if "is_revenue_valid" in df.columns:
        mask = (df["order_status"] == "Completed") & (df["is_revenue_valid"].astype(bool))
    else:
        mask = df["order_status"] == "Completed"
    return df.loc[mask].copy()


def calculate_wow_growth(
    current_value: float | int, previous_value: float | int | None
) -> float | None:
    """Compute week-over-week percentage change, returning None if baseline is 0 or missing."""
    if previous_value is None or pd.isna(previous_value) or float(previous_value) == 0.0:
        return None
    growth = ((float(current_value) - float(previous_value)) / float(previous_value)) * 100.0
    return round(growth, 2)


def _summarize_period(period_df: pd.DataFrame) -> dict[str, Any]:
    """Compute core volume/revenue metrics for any DataFrame slice."""
    completed = get_completed_orders(period_df)
    gross_orders = int(period_df["order_id"].nunique()) if not period_df.empty else 0
    total_orders = int(completed["order_id"].nunique()) if not completed.empty else 0
    cancelled_orders = int(
        period_df.loc[period_df["order_status"] == "Cancelled", "order_id"].nunique()
    )
    returned_orders = int(
        period_df.loc[period_df["order_status"] == "Returned", "order_id"].nunique()
    )
    total_revenue = round(float(completed["net_revenue"].sum()), 2) if not completed.empty else 0.0
    total_quantity = int(completed["quantity_sold"].sum()) if not completed.empty else 0
    aov = round(total_revenue / total_orders, 2) if total_orders > 0 else 0.0
    total_customers = (
        int(completed.loc[completed["customer_id"] != "UNKNOWN", "customer_id"].nunique())
        if not completed.empty
        else 0
    )

    cancellation_rate = round((cancelled_orders / gross_orders) * 100.0, 2) if gross_orders > 0 else 0.0
    return_rate = round((returned_orders / gross_orders) * 100.0, 2) if gross_orders > 0 else 0.0

    return {
        "total_revenue": total_revenue,
        "total_orders": total_orders,
        "gross_orders": gross_orders,
        "cancelled_orders": cancelled_orders,
        "returned_orders": returned_orders,
        "cancellation_rate_pct": cancellation_rate,
        "return_rate_pct": return_rate,
        "total_quantity_sold": total_quantity,
        "average_order_value": aov,
        "total_customers": total_customers,
    }


def calculate_kpis(
    df: pd.DataFrame,
    reference_week_start: pd.Timestamp | str | None = None,
    baseline_df: pd.DataFrame | None = None,
) -> dict[str, Any]:
    """Calculate all Phase 2 business KPIs and week-over-week comparisons.

    Args:
        df: Primary DataFrame slice for overall/selected-period KPIs.
        reference_week_start: Optional Monday date (YYYY-MM-DD or Timestamp) defining
            the reporting week for weekly metrics and WoW growth. Defaults to the latest
            week present in `df`.
        baseline_df: Optional broader DataFrame used to look up the previous calendar
            week (`reference_week_start - 7 days`) when `df` is narrowed to one week.

    Returns:
        Dictionary of structured KPI metrics ready for JSON serialization, dashboards,
        and weekly PDF/CSV reporting.
    """
    enriched = add_time_dimensions(df)
    history = add_time_dimensions(baseline_df) if baseline_df is not None else enriched

    overall = _summarize_period(enriched)
    completed = get_completed_orders(enriched)

    # Best-selling product (ranked by quantity_sold, ties broken by net_revenue)
    best_selling_product: dict[str, Any] = {
        "product_name": None,
        "quantity_sold": 0,
        "revenue": 0.0,
    }
    top_revenue_product: dict[str, Any] = {
        "product_name": None,
        "quantity_sold": 0,
        "revenue": 0.0,
    }
    if not completed.empty:
        prod_agg = (
            completed.groupby("product_name", as_index=False)
            .agg(
                quantity_sold=("quantity_sold", "sum"),
                revenue=("net_revenue", "sum"),
                orders=("order_id", "nunique"),
            )
        )
        top_qty_row = prod_agg.sort_values(
            ["quantity_sold", "revenue"], ascending=[False, False]
        ).iloc[0]
        best_selling_product = {
            "product_name": str(top_qty_row["product_name"]),
            "quantity_sold": int(top_qty_row["quantity_sold"]),
            "revenue": round(float(top_qty_row["revenue"]), 2),
        }

        top_rev_row = prod_agg.sort_values(
            ["revenue", "quantity_sold"], ascending=[False, False]
        ).iloc[0]
        top_revenue_product = {
            "product_name": str(top_rev_row["product_name"]),
            "quantity_sold": int(top_rev_row["quantity_sold"]),
            "revenue": round(float(top_rev_row["revenue"]), 2),
        }

    # Best-performing & lowest-performing category
    best_category: dict[str, Any] = {"product_category": None, "revenue": 0.0, "share_pct": 0.0}
    lowest_category: dict[str, Any] = {"product_category": None, "revenue": 0.0, "share_pct": 0.0}
    if not completed.empty:
        cat_agg = (
            completed.groupby("product_category", as_index=False)
            .agg(
                revenue=("net_revenue", "sum"),
                quantity_sold=("quantity_sold", "sum"),
                orders=("order_id", "nunique"),
            )
            .sort_values(["revenue", "quantity_sold"], ascending=[False, False])
        )
        total_rev = overall["total_revenue"]
        best_cat_row = cat_agg.iloc[0]
        low_cat_row = cat_agg.iloc[-1]
        best_category = {
            "product_category": str(best_cat_row["product_category"]),
            "revenue": round(float(best_cat_row["revenue"]), 2),
            "quantity_sold": int(best_cat_row["quantity_sold"]),
            "share_pct": round((float(best_cat_row["revenue"]) / total_rev) * 100.0, 2)
            if total_rev > 0
            else 0.0,
        }
        lowest_category = {
            "product_category": str(low_cat_row["product_category"]),
            "revenue": round(float(low_cat_row["revenue"]), 2),
            "quantity_sold": int(low_cat_row["quantity_sold"]),
            "share_pct": round((float(low_cat_row["revenue"]) / total_rev) * 100.0, 2)
            if total_rev > 0
            else 0.0,
        }

    # Region-wise revenue breakdown
    region_wise_revenue: dict[str, float] = {}
    best_region: dict[str, Any] = {"region": None, "revenue": 0.0, "share_pct": 0.0}
    lowest_region: dict[str, Any] = {"region": None, "revenue": 0.0, "share_pct": 0.0}
    if not completed.empty:
        reg_agg = (
            completed.groupby("region", as_index=False)
            .agg(revenue=("net_revenue", "sum"), orders=("order_id", "nunique"))
            .sort_values("revenue", ascending=False)
        )
        region_wise_revenue = {
            str(row["region"]): round(float(row["revenue"]), 2) for _, row in reg_agg.iterrows()
        }
        named_reg_agg = reg_agg.loc[reg_agg["region"] != "Unknown"]
        eval_reg_agg = named_reg_agg if not named_reg_agg.empty else reg_agg
        total_rev = overall["total_revenue"]
        top_reg = eval_reg_agg.iloc[0]
        low_reg = eval_reg_agg.iloc[-1]
        best_region = {
            "region": str(top_reg["region"]),
            "revenue": round(float(top_reg["revenue"]), 2),
            "orders": int(top_reg["orders"]),
            "share_pct": round((float(top_reg["revenue"]) / total_rev) * 100.0, 2)
            if total_rev > 0
            else 0.0,
        }
        lowest_region = {
            "region": str(low_reg["region"]),
            "revenue": round(float(low_reg["revenue"]), 2),
            "orders": int(low_reg["orders"]),
            "share_pct": round((float(low_reg["revenue"]) / total_rev) * 100.0, 2)
            if total_rev > 0
            else 0.0,
        }

    # Weekly KPI & Week-over-Week Comparison
    weekly_comparison: dict[str, Any] = {
        "reporting_week_start": None,
        "reporting_week_end": None,
        "reporting_week_label": None,
        "previous_week_start": None,
        "previous_week_end": None,
        "previous_week_label": None,
        "has_previous_week": False,
        "weekly_revenue": 0.0,
        "weekly_order_count": 0,
        "weekly_quantity_sold": 0,
        "weekly_average_order_value": 0.0,
        "previous_week_revenue": None,
        "previous_week_orders": None,
        "previous_week_quantity": None,
        "previous_week_aov": None,
        "wow_revenue_growth_pct": None,
        "wow_revenue_delta": None,
        "wow_orders_growth_pct": None,
        "wow_quantity_growth_pct": None,
        "wow_aov_growth_pct": None,
    }

    if not enriched.empty:
        if reference_week_start is not None:
            ref_start = pd.Timestamp(reference_week_start).normalize()
        else:
            ref_start = enriched["week_start"].max()

        ref_end = ref_start + pd.Timedelta(days=6)
        prev_start = ref_start - pd.Timedelta(days=7)
        prev_end = prev_start + pd.Timedelta(days=6)

        current_week_df = enriched.loc[enriched["week_start"] == ref_start]
        prev_week_df = history.loc[history["week_start"] == prev_start]

        curr_stats = _summarize_period(current_week_df)
        has_prev = not prev_week_df.empty
        prev_stats = _summarize_period(prev_week_df) if has_prev else None

        weekly_comparison.update(
            {
                "reporting_week_start": ref_start.strftime("%Y-%m-%d"),
                "reporting_week_end": ref_end.strftime("%Y-%m-%d"),
                "reporting_week_label": f"{ref_start:%Y-%m-%d} to {ref_end:%Y-%m-%d}",
                "previous_week_start": prev_start.strftime("%Y-%m-%d"),
                "previous_week_end": prev_end.strftime("%Y-%m-%d"),
                "previous_week_label": f"{prev_start:%Y-%m-%d} to {prev_end:%Y-%m-%d}",
                "has_previous_week": has_prev,
                "weekly_revenue": curr_stats["total_revenue"],
                "weekly_order_count": curr_stats["total_orders"],
                "weekly_quantity_sold": curr_stats["total_quantity_sold"],
                "weekly_average_order_value": curr_stats["average_order_value"],
                "previous_week_revenue": prev_stats["total_revenue"] if prev_stats else None,
                "previous_week_orders": prev_stats["total_orders"] if prev_stats else None,
                "previous_week_quantity": prev_stats["total_quantity_sold"] if prev_stats else None,
                "previous_week_aov": prev_stats["average_order_value"] if prev_stats else None,
                "wow_revenue_growth_pct": calculate_wow_growth(
                    curr_stats["total_revenue"],
                    prev_stats["total_revenue"] if prev_stats else None,
                ),
                "wow_revenue_delta": round(
                    curr_stats["total_revenue"] - prev_stats["total_revenue"], 2
                )
                if prev_stats
                else None,
                "wow_orders_growth_pct": calculate_wow_growth(
                    curr_stats["total_orders"],
                    prev_stats["total_orders"] if prev_stats else None,
                ),
                "wow_quantity_growth_pct": calculate_wow_growth(
                    curr_stats["total_quantity_sold"],
                    prev_stats["total_quantity_sold"] if prev_stats else None,
                ),
                "wow_aov_growth_pct": calculate_wow_growth(
                    curr_stats["average_order_value"],
                    prev_stats["average_order_value"] if prev_stats else None,
                ),
            }
        )

    date_min = (
        enriched["order_date"].min().strftime("%Y-%m-%d") if not enriched.empty else None
    )
    date_max = (
        enriched["order_date"].max().strftime("%Y-%m-%d") if not enriched.empty else None
    )

    return {
        "period_start": date_min,
        "period_end": date_max,
        **overall,
        "best_selling_product": best_selling_product,
        "top_revenue_product": top_revenue_product,
        "best_performing_category": best_category,
        "lowest_performing_category": lowest_category,
        "region_wise_revenue": region_wise_revenue,
        "best_performing_region": best_region,
        "lowest_performing_region": lowest_region,
        **weekly_comparison,
    }
