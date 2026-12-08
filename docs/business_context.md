# Business Context & KPI Definitions

## 1. Business Overview

**Organization:** NexLevr Retail (fictional multi-category e-commerce storefront used for the Nexlevr_1 Automated Weekly Business Reporting Pipeline).  
**Business Model:** Direct-to-consumer (D2C) online retail operating across four regional fulfillment zones (`North`, `South`, `East`, and `West`).

NexLevr Retail sells everyday consumer goods online and captures order-level transactional records through its e-commerce checkout and order management system.

## 2. Product Portfolio

The store carries **24 active SKUs** organized into **5 core product categories**:

| Product Category | Example Products | Typical Price Range (USD) |
| :--- | :--- | :--- |
| **Electronics** | Noise-canceling headphones, 27-inch IPS monitors, mechanical keyboards, portable SSDs, USB-C hubs | \$34.99 – \$249.00 |
| **Home & Kitchen** | Espresso coffee makers, HEPA air purifiers, cookware sets, electric kettles, LED desk lamps | \$32.00 – \$179.50 |
| **Office Supplies** | Ergonomic mesh office chairs, standing desk converters, laptop stands, desk mats, notebook packs | \$18.50 – \$219.00 |
| **Apparel & Accessories** | Laptop backpacks, travel duffels, merino wool sweaters, polarized sunglasses | \$49.50 – \$85.00 |
| **Fitness & Outdoors** | Adjustable dumbbell sets, smart fitness trackers, yoga mats, insulated water bottles | \$26.50 – \$149.00 |

## 3. Information Collected per Transaction

Each record in the transactional export represents a customer order and captures:

- **Order Identifiers & Timing:** `order_id`, `order_date`, `customer_id`
- **Product Details:** `product_name`, `product_category`
- **Financial & Volume Metrics:** `quantity_sold`, `unit_price`, `total_sales`
- **Operational & Fulfillment Attributes:** `region`, `payment_method`, `order_status`

## 4. Why Weekly Business Reporting Is Needed

Daily raw transaction exports contain formatting inconsistencies, duplicate rows, and unaggregated order lines, making manual spreadsheet review slow and error-prone. A **weekly reporting pipeline** provides leadership and operations teams with a reliable cadence to:

1. **Monitor Short-Term Revenue Momentum:** Identify week-over-week growth or dips early rather than waiting for month-end financial close.
2. **Detect Operational Anomalies Quickly:** Spot sudden spikes in `Cancelled` or `Returned` orders by region, product, or payment method.
3. **Align Inventory Replenishment:** Weekly SKU and category velocity prevents stockouts on fast-moving items and overstocking on slow movers.
4. **Evaluate Regional & Channel Shifts:** Track demand changes across regions and checkout preferences (`Credit Card`, `UPI`, `Debit Card`, `Net Banking`, `Cash on Delivery`).

## 5. Business Decisions Supported by This Data

- **Inventory & Procurement:** Prioritize purchase orders for top-selling SKUs and high-velocity categories ahead of demand peaks.
- **Marketing & Regional Campaigns:** Reallocate promotional spend toward underperforming regions or high-margin categories.
- **Checkout & Payment Optimization:** Investigate whether specific payment methods (such as `Cash on Delivery`) experience disproportionately higher cancellation or return rates.
- **Quality & Supplier Review:** Flag products with elevated return rates for supplier or product-description inspection.

## 6. Proposed Business Metrics (KPIs) & Calculation Rules

All revenue-generating KPIs below rely on a clear rule for **order status** (`Completed`, `Cancelled`, `Returned`).

> [!IMPORTANT]
> **Order Status Assumption:**  
> Only orders with `order_status == "Completed"` count toward **Net Revenue**, **Total Completed Orders**, **Total Quantity Sold**, and **Average Order Value (AOV)**.  
> `Cancelled` and `Returned` orders are **retained** in the cleaned dataset (with `is_revenue_valid = False` and `net_revenue = 0.0`) rather than deleted, so that cancellation rates and return rates can be monitored accurately alongside sales performance.

| Metric | Definition / Formula | Scope & Assumptions |
| :--- | :--- | :--- |
| **Total Revenue (Net Revenue)** | $\sum \text{net\_revenue}$ (equivalently $\sum \text{total\_sales}$ where `order_status == "Completed"`) | Excludes `Cancelled` and `Returned` orders so reported revenue reflects realized sales. |
| **Total Orders** | Count of unique `order_id` where `order_status == "Completed"` | Reported alongside **Gross Orders** (all statuses) and **Cancellation / Return Rates** for operational visibility. |
| **Total Quantity Sold** | $\sum \text{quantity\_sold}$ where `order_status == "Completed"` | Represents net units fulfilled; cancelled/returned units are excluded from demand velocity. |
| **Average Order Value (AOV)** | $\frac{\text{Total Revenue}}{\text{Total Completed Orders}}$ | Calculated over `Completed` orders only so zeroed/cancelled orders do not artificially depress basket size. |
| **Best-Selling Product** | `product_name` ranked #1 by units sold (and cross-checked by Net Revenue) | Evaluated on `Completed` orders; ties broken by Net Revenue. |
| **Best-Performing Category** | `product_category` ranked #1 by Net Revenue | Evaluated on `Completed` orders; secondary view by order share (%). |
| **Region-Wise Sales** | $\sum \text{net\_revenue}$ grouped by `region` | Includes `Unknown` bucket if any record lacks a region, ensuring totals reconcile 100% with Total Revenue. |
| **Weekly Revenue** | $\sum \text{net\_revenue}$ grouped by ISO/calendar week of `order_date` (Monday–Sunday) | Partial boundary weeks (first or last week if incomplete) should be flagged when computing week-over-week % change in Phase 2. |
