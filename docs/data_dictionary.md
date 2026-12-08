# Data Dictionary

This document describes all fields in the raw input dataset (`data/raw/sales.csv`) and the cleaned output dataset (`data/processed/sales_cleaned.csv`).

## 1. Raw & Cleaned Core Columns

| Column Name | Raw Type | Cleaned Type | Nullable (Cleaned) | Allowed Values / Format | Description |
| :--- | :--- | :--- | :---: | :--- | :--- |
| `order_id` | `str` | `str` | No | Pattern `ORD-XXXXX`, unique per row | Unique identifier for each customer order. |
| `order_date` | `str` | `datetime64` (stored as `YYYY-MM-DD`) | No | Valid calendar dates (`2026-08-06` to `2026-12-03`) | Date on which the customer placed the order. |
| `customer_id` | `str` | `str` | No | `CUST-XXXX` or `UNKNOWN` | Unique identifier for the purchasing customer; missing values imputed as `UNKNOWN`. |
| `product_name` | `str` | `str` | No | 24 distinct trimmed product names | Name of the product ordered. |
| `product_category` | `str` | `str` | No | `Electronics`, `Home & Kitchen`, `Office Supplies`, `Apparel & Accessories`, `Fitness & Outdoors` | Top-level retail merchandise category. |
| `quantity_sold` | `str` / mixed | `int64` | No | Integer `> 0` | Number of units ordered in the transaction. |
| `unit_price` | `float64` / mixed | `float64` | No | Decimal `> 0.00` (USD) | Selling price per unit of the product at the time of order. |
| `total_sales` | `float64` | `float64` | No | `round(quantity_sold * unit_price, 2)` (`> 0.00`) | Gross order value before adjusting for cancellation or return status. |
| `region` | `str` | `str` | No | `North`, `South`, `East`, `West`, `Unknown` | Geographic fulfillment/sales region for the order. |
| `payment_method` | `str` | `str` | No | `Credit Card`, `Debit Card`, `UPI`, `Net Banking`, `Cash on Delivery`, `Unknown` | Payment instrument used at checkout. |
| `order_status` | `str` | `str` | No | `Completed`, `Cancelled`, `Returned` | Final fulfillment state of the order. |

## 2. Derived Columns Added During Cleaning (`sales_cleaned.csv`)

| Column Name | Cleaned Type | Nullable | Derivation Logic | Purpose |
| :--- | :--- | :---: | :--- | :--- |
| `is_revenue_valid` | `bool` | No | `True` if `order_status == "Completed"` else `False` | Prevents accidental inclusion of cancelled or returned orders in revenue KPIs while preserving operational records. |
| `net_revenue` | `float64` | No | `total_sales` if `order_status == "Completed"` else `0.00` | Realized revenue used directly for Total Revenue, AOV, Region-Wise Sales, and Weekly Revenue aggregations. |
