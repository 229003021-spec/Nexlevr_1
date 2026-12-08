# Dataset Documentation

## 1. Dataset Origin & Provenance

- **File Path:** `data/raw/sales.csv`
- **Origin Type:** **100% Synthetic Dataset** (generated deterministically with fixed random seed `42`).
- **Real-World Data Mixing:** **None.** No real customer, order, or proprietary company records are mixed with this synthetic dataset.
- **Reason for Synthetic Generation:** The project requires a complete 11-column retail e-commerce schema (`Order ID`, `Order Date`, `Customer ID`, `Product Name`, `Product Category`, `Quantity Sold`, `Unit Price`, `Total Sales`, `Region`, `Payment Method`, `Order Status`) spanning multiple months/weeks, along with realistic data quality issues to exercise Day 2 extraction, cleaning, and validation.

## 2. Initial Raw Dataset Exploration Summary

Inspection was performed directly on `data/raw/sales.csv` prior to any cleaning:

- **Total Raw Records:** `765` rows (750 base orders + 15 exact duplicate rows)
- **Total Columns:** `11`
- **Column Names & Raw Pandas Dtypes:**
  - `order_id` (`str`)
  - `order_date` (`str`)
  - `customer_id` (`str`)
  - `product_name` (`str`)
  - `product_category` (`str`)
  - `quantity_sold` (`str` — coerced to object/string due to 1 non-numeric value `"two"`)
  - `unit_price` (`float64` — with 1 `NaN` from `"N/A"`)
  - `total_sales` (`float64`)
  - `region` (`str`)
  - `payment_method` (`str`)
  - `order_status` (`str`)

### Missing Values (Raw)

| Column | Missing Count | Notes |
| :--- | :---: | :--- |
| `order_id` | 0 | Complete |
| `order_date` | 2 | Plus 1 unparseable string (`"2026-13-45"`), making 3 invalid dates total |
| `customer_id` | 4 | Imputable as `"UNKNOWN"` |
| `product_name` | 0 | Complete (1 record has leading/trailing spaces) |
| `product_category` | 0 | Complete (casing/whitespace inconsistencies present) |
| `quantity_sold` | 0 | Contains 1 non-numeric entry (`"two"`) and 3 non-positive numbers (`-2`, `-1`, `0`) |
| `unit_price` | 1 | Contains `"N/A"` plus 2 non-positive numbers (`-19.99`, `0.00`) |
| `total_sales` | 8 | Recoverable via `quantity_sold * unit_price` where quantity and price are valid |
| `region` | 5 | Imputable as `"Unknown"` |
| `payment_method` | 6 | Imputable as `"Unknown"` |
| `order_status` | 0 | Complete (casing inconsistencies present) |

### Duplicates & Unique Counts (Raw)

- **Exact Duplicate Rows:** `15`
- **Unique `order_id` Values:** `750`
- **Unique `customer_id` Values:** `263` (non-null)
- **Unique `product_name` Values:** `25` raw strings (reduces to `24` distinct products after whitespace trimming)
- **Unique `product_category` Values:** `7` raw strings (reduces to `5` canonical categories after normalization)
- **Unique `region` Values:** `11` raw strings (reduces to `4` regions + `Unknown` after normalization)
- **Unique `payment_method` Values:** `13` raw strings (reduces to `5` methods + `Unknown` after normalization)
- **Unique `order_status` Values:** `5` raw strings (reduces to `3` statuses: `Completed`, `Cancelled`, `Returned`)

### Date Range (Raw Parseable Dates)

- **Parseable Dates:** `762` of `765` rows (using format-aware parsing for `YYYY-MM-DD`, `YYYY/MM/DD`, and `DD-MM-YYYY`)
- **Invalid / Missing Dates:** `3` rows (`""`, `"N/A"`, `"2026-13-45"`)
- **Minimum Order Date:** `2026-08-06`
- **Maximum Order Date:** `2026-12-03`
- **Coverage:** ~17 weeks (~4 months) of continuous weekly order activity

### Raw Numerical Statistics (Before Cleaning)

| Metric | `quantity_sold` (coerced, n=764) | `unit_price` (n=764) | `total_sales` (n=757) |
| :--- | :---: | :---: | :---: |
| **Mean** | 1.81 | \$90.86 | \$166.50 |
| **Std Dev** | 1.10 | \$63.69 | \$174.41 |
| **Min** | -2.00 | -\$19.99 | -\$318.00 |
| **25%** | 1.00 | \$34.99 | \$49.50 |
| **50% (Median)** | 1.00 | \$78.00 | \$114.00 |
| **75%** | 2.00 | \$129.99 | \$219.00 |
| **Max** | 5.00 | \$249.00 | \$1,245.00 |

## 3. Identified Data Quality Issues & Cleaning Plan

1. **Exact Duplicate Records (15 rows):** Remove exact duplicates while keeping the first occurrence (`keep="first"`).
2. **Mixed & Invalid Order Dates (12 mixed format, 3 invalid):** Parse `YYYY-MM-DD`, `YYYY/MM/DD`, and `DD-MM-YYYY` explicitly without day/month swapping; drop rows with unparseable/missing `order_date` because weekly aggregation requires a valid order date.
3. **Casing, Whitespace, and Abbreviation Inconsistencies:**
   - Trim whitespace across all text fields.
   - Normalize `region` to Title Case (`North`, `South`, `East`, `West`).
   - Normalize `product_category` (`Electronics`, `Home & Kitchen`, `Office Supplies`, `Apparel & Accessories`, `Fitness & Outdoors`).
   - Normalize `payment_method` (including mapping `"COD"` -> `"Cash on Delivery"`, `"NetBanking"` -> `"Net Banking"`, `"upi"` -> `"UPI"`).
   - Normalize `order_status` (`Completed`, `Cancelled`, `Returned`).
4. **Missing Categorical / Identifier Values:** Impute missing `customer_id` as `"UNKNOWN"`, missing `region` as `"Unknown"`, and missing `payment_method` as `"Unknown"` rather than deleting otherwise valid sales rows.
5. **Invalid Quantities & Unit Prices:** Coerce to numeric; drop rows where `quantity_sold` or `unit_price` is missing/non-numeric or `<= 0` (cannot infer valid unit volume or catalog price safely).
6. **Missing or Mismatched `total_sales`:** Recompute `total_sales = round(quantity_sold * unit_price, 2)` wherever `total_sales` is missing or deviates from `quantity_sold * unit_price` by more than `0.01`.
7. **Cancelled & Returned Orders:** Retain in `data/processed/sales_cleaned.csv` and add `is_revenue_valid` (`True` only for `Completed`) and `net_revenue` (`total_sales` if `Completed`, else `0.0`).
