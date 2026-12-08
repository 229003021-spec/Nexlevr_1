# Nexlevr_1 – Automated Weekly Business Reporting Pipeline

## 1. Project Overview

**Nexlevr_1** (Quest 1 – Automated Report Pipeline) is an end-to-end data analytics engineering project designed to collect, inspect, clean, validate, and prepare retail sales data for automated weekly executive reporting.

This repository currently implements **Phase 1 (Day 1 & Day 2)**: business understanding, dataset selection/documentation, and a modular Python extraction, inspection, cleaning, and validation pipeline.

---

## 2. Business Problem

**NexLevr Retail**, a multi-category direct-to-consumer (D2C) e-commerce store, exports raw order transactions containing formatting inconsistencies, duplicate rows, mixed date formats, missing fields, and occasional invalid numeric entries. Manually reconciling these spreadsheets each week is slow, error-prone, and delays leadership visibility into:

- Week-over-week revenue momentum
- High-performing SKUs and product categories
- Regional sales performance
- Order cancellation and return spikes across payment channels

---

## 3. Project Objectives

- Establish clear business context and unambiguous KPI definitions (especially around `Completed`, `Cancelled`, and `Returned` orders).
- Produce a documented, reproducible retail sales dataset suitable for weekly aggregation.
- Build a modular Python + Pandas pipeline (`extract` -> `inspect` -> `clean` -> `validate` -> `save`) that preserves raw data untouched.
- Persist a verified, analysis-ready dataset (`data/processed/sales_cleaned.csv`) for downstream analytics, dashboarding, and scheduling in later phases.

---

## 4. Dataset Information

- **Raw File:** `data/raw/sales.csv`
- **Cleaned Output:** `data/processed/sales_cleaned.csv`
- **Origin:** 100% synthetic retail e-commerce dataset (deterministic seed `42`; no real-world customer records mixed in).
- **Raw Volume:** `765` rows x `11` columns (`750` base orders + `15` exact duplicate rows).
- **Cleaned Volume:** `740` validated orders x `13` columns (`653` Completed, `56` Cancelled, `31` Returned).
- **Date Coverage:** `2026-08-06` to `2026-12-03` (~17 weeks across 5 product categories and 4 sales regions).

Full details are documented in [docs/dataset_documentation.md](docs/dataset_documentation.md) and [docs/data_dictionary.md](docs/data_dictionary.md).

---

## 5. Technology Stack

- **Language:** Python 3.13
- **Data Processing:** `pandas`, `numpy`
- **Excel Support:** `openpyxl`
- **Version Control:** Git / GitHub

---

## 6. Repository Structure

```text
Nexlevr_1/
│
├── data/
│   ├── raw/
│   │   └── sales.csv                 # Original untouched raw dataset
│   │
│   └── processed/
│       └── sales_cleaned.csv         # Cleaned & validated dataset
│
├── docs/
│   ├── business_context.md           # Business overview, decisions & KPI definitions
│   ├── dataset_documentation.md      # Dataset origin, exploration & cleaning plan
│   └── data_dictionary.md            # Schema definitions for raw & cleaned datasets
│
├── src/
│   ├── __init__.py
│   ├── extract.py                    # CSV/Excel extraction & schema preview
│   ├── inspect_data.py               # Missing, duplicate, type, numeric & date profiling
│   └── clean.py                      # Cleaning rules, validation checks & CSV export
│
├── main.py                           # End-to-end Phase 1 pipeline runner
├── requirements.txt                  # Python package dependencies
├── .gitignore                        # Git ignore rules
└── README.md                         # Project documentation
```

---

## 7. Day 1 Implementation Details

- Generated a realistic 11-column retail sales dataset (`data/raw/sales.csv`) with `765` raw records covering `~17` weeks and realistic data quality anomalies.
- Defined business context, analytical decisions, and KPI formulas (Total Revenue, Total Orders, Total Quantity Sold, Average Order Value, Best-Selling Product, Best-Performing Category, Region-Wise Sales, and Weekly Revenue) in [docs/business_context.md](docs/business_context.md).
- Documented raw exploration metrics and cleaning decisions in [docs/dataset_documentation.md](docs/dataset_documentation.md) and field-level specifications in [docs/data_dictionary.md](docs/data_dictionary.md).

---

## 8. Day 2 Implementation Details

- **`src/extract.py`:** Loads `.csv`, `.xlsx`, or `.xls` datasets into a Pandas DataFrame, displays dataset dimensions, column types, and the first 5 rows, and handles missing or invalid files gracefully without altering raw data.
- **`src/inspect_data.py`:** Profiles missing values, exact/ID duplicates, column dtypes, unique values, categorical distributions, coerced numerical summary statistics, and safe date bounds.
- **`src/clean.py`:**
  - Removes `15` exact duplicate rows (`keep="first"`).
  - Normalizes whitespace, casing, and aliases (`COD` -> `Cash on Delivery`, `upi` -> `UPI`, `NetBanking` -> `Net Banking`).
  - Imputes missing non-critical fields (`customer_id` -> `UNKNOWN`, `region`/`payment_method` -> `Unknown`).
  - Parses mixed date formats (`YYYY-MM-DD`, `YYYY/MM/DD`, `DD-MM-YYYY`) without day/month swapping and drops `3` invalid/missing date rows.
  - Enforces positive integer quantities and positive prices (`7` invalid rows dropped).
  - Recomputes `8` missing and `6` mismatched `total_sales` values (`quantity_sold * unit_price`).
  - Retains `Cancelled` (`56`) and `Returned` (`31`) orders with explicit `is_revenue_valid` and `net_revenue` columns.
  - Validates schema, nulls, data types, domain values, duplicates, business rules, and reloaded CSV integrity before completing.
- **`main.py`:** Orchestrates steps 1–6 in sequence and prints a complete execution summary.

---

## 9. Installation Instructions

1. Navigate to the `Nexlevr_1` repository folder:
   ```bash
   cd Nexlevr_1
   ```
2. (Optional) Create and activate a virtual environment:
   ```bash
   python -m venv .venv
   # Windows PowerShell:
   .venv\Scripts\Activate.ps1
   # macOS / Linux:
   source .venv/bin/activate
   ```
3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

---

## 10. How to Execute the Python Scripts

Run the full Day 1 & Day 2 pipeline:

```bash
python main.py
```

Optional custom input/output paths:

```bash
python main.py --raw-path data/raw/sales.csv --output-path data/processed/sales_cleaned.csv
```

You can also run individual modules independently for debugging:

```bash
python -m src.extract
python -m src.inspect_data
python -m src.clean
```

---

## 11. Expected Output

Running `python main.py` prints:

1. **Step 1 – Data Extraction Overview:** Source path, shape (`765 rows x 11 columns`), column dtypes, and first 5 rows.
2. **Step 2 – Raw Data Inspection Report:** Missing value table, duplicate counts, unique counts, categorical distributions, numerical summary statistics, and date bounds (`2026-08-06` to `2026-12-03`).
3. **Steps 3–5 – Cleaning, Validation & Execution Summary:** Row-level audit (`765` raw -> `740` cleaned across `653` Completed, `56` Cancelled, `31` Returned orders), `$107,826.02` realized net revenue, validation confirmation (`PASSED`), and writes `data/processed/sales_cleaned.csv`.

---

## 12. Future Development Phases

The following capabilities are intentionally scoped out of Phase 1 and planned for subsequent development phases:

- **Day 3+ KPI Aggregation & Weekly Analytics Engine:** Automated calculation of weekly revenue, week-over-week growth, top products/categories, and regional summaries.
- **Interactive Business Dashboard:** Visual reporting layer (e.g., Streamlit / Plotly / Power BI) built on top of `sales_cleaned.csv`.
- **Automated Weekly Report Generation & Scheduling:** Scheduled execution, automated report exports (PDF/HTML/email), and production deployment.
