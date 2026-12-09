"""Business analysis module for the Nexlevr_1 automated weekly reporting pipeline.

Consumes `data/processed/sales_cleaned.csv` and produces time-series, product,
category, and regional analytical tables plus serialized Day 3 artifacts.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
import pandas as pd

from src.insights import generate_business_insights
from src.kpi import (
    add_time_dimensions,
    calculate_kpis,
    calculate_wow_growth,
    get_completed_orders,
)


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CLEANED_PATH = PROJECT_ROOT / "data" / "processed" / "sales_cleaned.csv"
DEFAULT_PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"

REQUIRED_CLEANED_COLUMNS = [
    "order_id",
    "order_date",
    "customer_id",
    "product_name",
    "product_category",
    "quantity_sold",
    "unit_price",
    "total_sales",
    "region",
    "payment_method",
    "order_status",
    "is_revenue_valid",
    "net_revenue",
]


def load_cleaned_data(file_path: str | Path = DEFAULT_CLEANED_PATH) -> pd.DataFrame:
    """Load the validated cleaned sales dataset from CSV.

    Raises:
        FileNotFoundError: If `sales_cleaned.csv` is missing.
        ValueError: If required columns are missing or the dataset is empty.
    """
    source = Path(file_path)
    if not source.exists():
        raise FileNotFoundError(
            f"Cleaned dataset not found at '{source}'. "
            "Run `python main.py` first to generate data/processed/sales_cleaned.csv."
        )

    df = pd.read_csv(source, parse_dates=["order_date"])
    missing_cols = [col for col in REQUIRED_CLEANED_COLUMNS if col not in df.columns]
    if missing_cols:
        raise ValueError(f"Cleaned dataset is missing expected columns: {missing_cols}")

    if df.empty:
        raise ValueError(f"Cleaned dataset at '{source}' is empty.")

    df["is_revenue_valid"] = df["is_revenue_valid"].astype(bool)
    df["quantity_sold"] = df["quantity_sold"].astype("int64")
    df["unit_price"] = df["unit_price"].astype("float64")
    df["total_sales"] = df["total_sales"].astype("float64")
    df["net_revenue"] = df["net_revenue"].astype("float64")
    return df


def analyze_daily_sales(df: pd.DataFrame) -> pd.DataFrame:
    """Aggregate realized sales and order volume at daily granularity."""
    if df.empty:
        return pd.DataFrame(
            columns=[
                "order_date",
                "completed_orders",
                "gross_orders",
                "quantity_sold",
                "total_revenue",
                "average_order_value",
            ]
        )

    enriched = add_time_dimensions(df)
    completed = get_completed_orders(enriched)

    gross_daily = enriched.groupby("order_date", as_index=False).agg(
        gross_orders=("order_id", "nunique")
    )
    comp_daily = completed.groupby("order_date", as_index=False).agg(
        completed_orders=("order_id", "nunique"),
        quantity_sold=("quantity_sold", "sum"),
        total_revenue=("net_revenue", "sum"),
    )

    daily = gross_daily.merge(comp_daily, on="order_date", how="left").fillna(
        {"completed_orders": 0, "quantity_sold": 0, "total_revenue": 0.0}
    )
    daily["completed_orders"] = daily["completed_orders"].astype("int64")
    daily["quantity_sold"] = daily["quantity_sold"].astype("int64")
    daily["total_revenue"] = daily["total_revenue"].round(2)
    daily["average_order_value"] = daily.apply(
        lambda r: round(r["total_revenue"] / r["completed_orders"], 2)
        if r["completed_orders"] > 0
        else 0.0,
        axis=1,
    )
    return daily.sort_values("order_date").reset_index(drop=True)


def analyze_weekly_sales(df: pd.DataFrame) -> pd.DataFrame:
    """Aggregate sales by Monday-Sunday calendar weeks with true prior-week WoW growth."""
    if df.empty:
        return pd.DataFrame(
            columns=[
                "week_start",
                "week_end",
                "week_label",
                "completed_orders",
                "gross_orders",
                "cancelled_orders",
                "returned_orders",
                "quantity_sold",
                "total_revenue",
                "average_order_value",
                "prev_week_revenue",
                "wow_revenue_growth_pct",
            ]
        )

    enriched = add_time_dimensions(df)
    completed = get_completed_orders(enriched)

    gross_weekly = enriched.groupby(["week_start", "week_end", "week_label"], as_index=False).agg(
        gross_orders=("order_id", "nunique")
    )
    cancelled_weekly = (
        enriched.loc[enriched["order_status"] == "Cancelled"]
        .groupby("week_start", as_index=False)
        .agg(cancelled_orders=("order_id", "nunique"))
    )
    returned_weekly = (
        enriched.loc[enriched["order_status"] == "Returned"]
        .groupby("week_start", as_index=False)
        .agg(returned_orders=("order_id", "nunique"))
    )
    comp_weekly = completed.groupby("week_start", as_index=False).agg(
        completed_orders=("order_id", "nunique"),
        quantity_sold=("quantity_sold", "sum"),
        total_revenue=("net_revenue", "sum"),
    )

    weekly = (
        gross_weekly.merge(comp_weekly, on="week_start", how="left")
        .merge(cancelled_weekly, on="week_start", how="left")
        .merge(returned_weekly, on="week_start", how="left")
        .fillna(
            {
                "completed_orders": 0,
                "cancelled_orders": 0,
                "returned_orders": 0,
                "quantity_sold": 0,
                "total_revenue": 0.0,
            }
        )
        .sort_values("week_start")
        .reset_index(drop=True)
    )

    for col in ("completed_orders", "gross_orders", "cancelled_orders", "returned_orders", "quantity_sold"):
        weekly[col] = weekly[col].astype("int64")

    weekly["total_revenue"] = weekly["total_revenue"].round(2)
    weekly["average_order_value"] = weekly.apply(
        lambda r: round(r["total_revenue"] / r["completed_orders"], 2)
        if r["completed_orders"] > 0
        else 0.0,
        axis=1,
    )

    # Look up true previous calendar week (week_start - 7 days) so gaps never misalign WoW
    revenue_lookup = dict(zip(weekly["week_start"], weekly["total_revenue"]))
    prev_revs: list[float | None] = []
    wow_growths: list[float | None] = []
    for _, row in weekly.iterrows():
        prev_week_key = row["week_start"] - pd.Timedelta(days=7)
        prev_rev = revenue_lookup.get(prev_week_key)
        prev_revs.append(prev_rev)
        wow_growths.append(calculate_wow_growth(row["total_revenue"], prev_rev))

    weekly["prev_week_revenue"] = prev_revs
    weekly["wow_revenue_growth_pct"] = wow_growths
    return weekly


def analyze_monthly_sales(df: pd.DataFrame) -> pd.DataFrame:
    """Aggregate realized sales and order volume by calendar month (YYYY-MM)."""
    if df.empty:
        return pd.DataFrame(
            columns=[
                "year_month",
                "completed_orders",
                "gross_orders",
                "quantity_sold",
                "total_revenue",
                "average_order_value",
            ]
        )

    enriched = add_time_dimensions(df)
    completed = get_completed_orders(enriched)

    gross_monthly = enriched.groupby("year_month", as_index=False).agg(
        gross_orders=("order_id", "nunique")
    )
    comp_monthly = completed.groupby("year_month", as_index=False).agg(
        completed_orders=("order_id", "nunique"),
        quantity_sold=("quantity_sold", "sum"),
        total_revenue=("net_revenue", "sum"),
    )

    monthly = gross_monthly.merge(comp_monthly, on="year_month", how="left").fillna(
        {"completed_orders": 0, "quantity_sold": 0, "total_revenue": 0.0}
    )
    monthly["completed_orders"] = monthly["completed_orders"].astype("int64")
    monthly["quantity_sold"] = monthly["quantity_sold"].astype("int64")
    monthly["total_revenue"] = monthly["total_revenue"].round(2)
    monthly["average_order_value"] = monthly.apply(
        lambda r: round(r["total_revenue"] / r["completed_orders"], 2)
        if r["completed_orders"] > 0
        else 0.0,
        axis=1,
    )
    return monthly.sort_values("year_month").reset_index(drop=True)


def analyze_products(df: pd.DataFrame) -> pd.DataFrame:
    """Compute product-level performance metrics sorted by realized revenue."""
    if df.empty:
        return pd.DataFrame(
            columns=[
                "product_name",
                "product_category",
                "completed_orders",
                "gross_orders",
                "cancelled_orders",
                "returned_orders",
                "quantity_sold",
                "total_revenue",
                "average_unit_price",
                "revenue_share_pct",
                "return_rate_pct",
            ]
        )

    completed = get_completed_orders(df)

    gross_prod = df.groupby(["product_name", "product_category"], as_index=False).agg(
        gross_orders=("order_id", "nunique"),
        average_unit_price=("unit_price", "mean"),
    )
    cancelled_prod = (
        df.loc[df["order_status"] == "Cancelled"]
        .groupby("product_name", as_index=False)
        .agg(cancelled_orders=("order_id", "nunique"))
    )
    returned_prod = (
        df.loc[df["order_status"] == "Returned"]
        .groupby("product_name", as_index=False)
        .agg(returned_orders=("order_id", "nunique"))
    )
    comp_prod = completed.groupby("product_name", as_index=False).agg(
        completed_orders=("order_id", "nunique"),
        quantity_sold=("quantity_sold", "sum"),
        total_revenue=("net_revenue", "sum"),
    )

    products = (
        gross_prod.merge(comp_prod, on="product_name", how="left")
        .merge(cancelled_prod, on="product_name", how="left")
        .merge(returned_prod, on="product_name", how="left")
        .fillna(
            {
                "completed_orders": 0,
                "cancelled_orders": 0,
                "returned_orders": 0,
                "quantity_sold": 0,
                "total_revenue": 0.0,
            }
        )
    )

    for col in ("completed_orders", "gross_orders", "cancelled_orders", "returned_orders", "quantity_sold"):
        products[col] = products[col].astype("int64")

    products["total_revenue"] = products["total_revenue"].round(2)
    products["average_unit_price"] = products["average_unit_price"].round(2)
    total_rev = float(products["total_revenue"].sum())
    products["revenue_share_pct"] = (
        (products["total_revenue"] / total_rev * 100.0).round(2) if total_rev > 0 else 0.0
    )
    products["return_rate_pct"] = products.apply(
        lambda r: round(r["returned_orders"] / r["gross_orders"] * 100.0, 2)
        if r["gross_orders"] > 0
        else 0.0,
        axis=1,
    )

    return products.sort_values(
        ["total_revenue", "quantity_sold"], ascending=[False, False]
    ).reset_index(drop=True)


def get_top_products(product_df: pd.DataFrame, by: str = "total_revenue", n: int = 5) -> pd.DataFrame:
    """Return top `n` products sorted by `by` ('total_revenue' or 'quantity_sold')."""
    if product_df.empty:
        return product_df.copy()
    tie_breaker = "quantity_sold" if by == "total_revenue" else "total_revenue"
    return (
        product_df.sort_values([by, tie_breaker], ascending=[False, False])
        .head(n)
        .reset_index(drop=True)
    )


def analyze_categories(df: pd.DataFrame) -> pd.DataFrame:
    """Compute category-level sales, volume, AOV, and revenue share."""
    if df.empty:
        return pd.DataFrame(
            columns=[
                "product_category",
                "completed_orders",
                "gross_orders",
                "quantity_sold",
                "total_revenue",
                "average_order_value",
                "revenue_share_pct",
            ]
        )

    completed = get_completed_orders(df)
    gross_cat = df.groupby("product_category", as_index=False).agg(
        gross_orders=("order_id", "nunique")
    )
    comp_cat = completed.groupby("product_category", as_index=False).agg(
        completed_orders=("order_id", "nunique"),
        quantity_sold=("quantity_sold", "sum"),
        total_revenue=("net_revenue", "sum"),
    )

    categories = gross_cat.merge(comp_cat, on="product_category", how="left").fillna(
        {"completed_orders": 0, "quantity_sold": 0, "total_revenue": 0.0}
    )
    categories["completed_orders"] = categories["completed_orders"].astype("int64")
    categories["quantity_sold"] = categories["quantity_sold"].astype("int64")
    categories["total_revenue"] = categories["total_revenue"].round(2)

    total_rev = float(categories["total_revenue"].sum())
    categories["average_order_value"] = categories.apply(
        lambda r: round(r["total_revenue"] / r["completed_orders"], 2)
        if r["completed_orders"] > 0
        else 0.0,
        axis=1,
    )
    categories["revenue_share_pct"] = (
        (categories["total_revenue"] / total_rev * 100.0).round(2) if total_rev > 0 else 0.0
    )

    return categories.sort_values(
        ["total_revenue", "quantity_sold"], ascending=[False, False]
    ).reset_index(drop=True)


def analyze_regions(df: pd.DataFrame) -> pd.DataFrame:
    """Compute regional sales, order counts, unit volume, and operational rates."""
    if df.empty:
        return pd.DataFrame(
            columns=[
                "region",
                "completed_orders",
                "gross_orders",
                "cancelled_orders",
                "returned_orders",
                "quantity_sold",
                "total_revenue",
                "average_order_value",
                "revenue_share_pct",
                "return_rate_pct",
            ]
        )

    completed = get_completed_orders(df)
    gross_reg = df.groupby("region", as_index=False).agg(gross_orders=("order_id", "nunique"))
    cancelled_reg = (
        df.loc[df["order_status"] == "Cancelled"]
        .groupby("region", as_index=False)
        .agg(cancelled_orders=("order_id", "nunique"))
    )
    returned_reg = (
        df.loc[df["order_status"] == "Returned"]
        .groupby("region", as_index=False)
        .agg(returned_orders=("order_id", "nunique"))
    )
    comp_reg = completed.groupby("region", as_index=False).agg(
        completed_orders=("order_id", "nunique"),
        quantity_sold=("quantity_sold", "sum"),
        total_revenue=("net_revenue", "sum"),
    )

    regions = (
        gross_reg.merge(comp_reg, on="region", how="left")
        .merge(cancelled_reg, on="region", how="left")
        .merge(returned_reg, on="region", how="left")
        .fillna(
            {
                "completed_orders": 0,
                "cancelled_orders": 0,
                "returned_orders": 0,
                "quantity_sold": 0,
                "total_revenue": 0.0,
            }
        )
    )

    for col in ("completed_orders", "gross_orders", "cancelled_orders", "returned_orders", "quantity_sold"):
        regions[col] = regions[col].astype("int64")

    regions["total_revenue"] = regions["total_revenue"].round(2)
    total_rev = float(regions["total_revenue"].sum())
    regions["average_order_value"] = regions.apply(
        lambda r: round(r["total_revenue"] / r["completed_orders"], 2)
        if r["completed_orders"] > 0
        else 0.0,
        axis=1,
    )
    regions["revenue_share_pct"] = (
        (regions["total_revenue"] / total_rev * 100.0).round(2) if total_rev > 0 else 0.0
    )
    regions["return_rate_pct"] = regions.apply(
        lambda r: round(r["returned_orders"] / r["gross_orders"] * 100.0, 2)
        if r["gross_orders"] > 0
        else 0.0,
        axis=1,
    )

    return regions.sort_values(
        ["total_revenue", "completed_orders"], ascending=[False, False]
    ).reset_index(drop=True)


def run_full_analysis(
    cleaned_path: str | Path = DEFAULT_CLEANED_PATH,
    output_dir: str | Path = DEFAULT_PROCESSED_DIR,
) -> dict[str, Any]:
    """Run all Day 3 analyses on cleaned data and persist processed artifacts."""
    df = load_cleaned_data(cleaned_path)
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    daily_df = analyze_daily_sales(df)
    weekly_df = analyze_weekly_sales(df)
    monthly_df = analyze_monthly_sales(df)
    product_df = analyze_products(df)
    category_df = analyze_categories(df)
    region_df = analyze_regions(df)
    kpis = calculate_kpis(df)
    insights = generate_business_insights(
        kpis=kpis,
        weekly_df=weekly_df,
        product_df=product_df,
        category_df=category_df,
        region_df=region_df,
    )

    # Save tabular analysis outputs
    weekly_export = weekly_df.copy()
    weekly_export["week_start"] = weekly_export["week_start"].dt.strftime("%Y-%m-%d")
    weekly_export["week_end"] = weekly_export["week_end"].dt.strftime("%Y-%m-%d")
    weekly_export.to_csv(out_dir / "weekly_analysis.csv", index=False, encoding="utf-8")
    product_df.to_csv(out_dir / "product_analysis.csv", index=False, encoding="utf-8")
    region_df.to_csv(out_dir / "region_analysis.csv", index=False, encoding="utf-8")

    # Save KPI summary + top highlights + automated insights to JSON
    kpi_payload = {
        **kpis,
        "top_5_products_by_quantity": get_top_products(product_df, by="quantity_sold", n=5)[
            ["product_name", "product_category", "quantity_sold", "total_revenue"]
        ].to_dict(orient="records"),
        "top_5_products_by_revenue": get_top_products(product_df, by="total_revenue", n=5)[
            ["product_name", "product_category", "quantity_sold", "total_revenue"]
        ].to_dict(orient="records"),
        "category_breakdown": category_df.to_dict(orient="records"),
        "insights": insights,
    }
    with (out_dir / "kpi_summary.json").open("w", encoding="utf-8") as fp:
        json.dump(kpi_payload, fp, indent=2)

    return {
        "kpis": kpis,
        "insights": insights,
        "daily_df": daily_df,
        "weekly_df": weekly_df,
        "monthly_df": monthly_df,
        "product_df": product_df,
        "category_df": category_df,
        "region_df": region_df,
        "output_files": {
            "kpi_summary": out_dir / "kpi_summary.json",
            "weekly_analysis": out_dir / "weekly_analysis.csv",
            "product_analysis": out_dir / "product_analysis.csv",
            "region_analysis": out_dir / "region_analysis.csv",
        },
    }


if __name__ == "__main__":
    results = run_full_analysis()
    kpis = results["kpis"]
    print("=" * 70)
    print("DAY 3: BUSINESS DATA ANALYSIS & KPI SUMMARY")
    print("=" * 70)
    print(f"Period                  : {kpis['period_start']} to {kpis['period_end']}")
    print(f"Total Revenue           : ${kpis['total_revenue']:,.2f}")
    print(f"Total Completed Orders  : {kpis['total_orders']:,} (Gross: {kpis['gross_orders']:,})")
    print(f"Total Quantity Sold     : {kpis['total_quantity_sold']:,}")
    print(f"Average Order Value     : ${kpis['average_order_value']:,.2f}")
    print(f"Total Customers (known) : {kpis['total_customers']:,}")
    print(f"Latest Week Revenue     : ${kpis['weekly_revenue']:,.2f} ({kpis['reporting_week_label']})")
    print(f"Latest Week Orders      : {kpis['weekly_order_count']:,}")
    print(f"WoW Revenue Growth (%)  : {kpis['wow_revenue_growth_pct']}")
    print(f"Best-Selling Product    : {kpis['best_selling_product']['product_name']}")
    print(f"Best Category           : {kpis['best_performing_category']['product_category']}")
    print(f"Best Region             : {kpis['best_performing_region']['region']}")
    print("\nAutomated Insights:")
    for idx, line in enumerate(results["insights"], start=1):
        print(f"  {idx}. {line}")
    print("\nSaved Outputs:")
    for name, path in results["output_files"].items():
        print(f"  - {name:<18}: {path}")
