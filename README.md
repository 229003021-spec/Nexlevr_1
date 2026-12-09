# Nexlevr_1 – Automated Weekly Business Reporting Pipeline

## 1. Project Overview

**Nexlevr_1** (Quest 1 – Automated Report Pipeline) is an end-to-end retail business intelligence and automated weekly reporting system built with Python, Pandas, Streamlit, Plotly, ReportLab, Pytest, and GitHub Actions.

It automates the full analytics lifecycle: extracting raw transactional sales exports, inspecting and cleaning data quality anomalies, validating business rules, computing core KPIs and rule-based insights, serving an interactive executive dashboard, and generating weekly PDF and CSV reports automatically every Monday.

---

## 2. Problem Statement

**NexLevr Retail**, a multi-category direct-to-consumer (D2C) e-commerce store operating across four regions (`North`, `South`, `East`, `West`), receives raw order exports containing exact duplicate rows, mixed date formats, inconsistent category/payment labels, missing attributes, and occasional invalid quantities or prices.

Reconciling these exports manually every week is time-consuming, error-prone, and delays leadership visibility into revenue momentum, SKU velocity, regional performance, and cancellation/return spikes.

---

## 3. Project Objectives

- Establish clear business definitions and KPI rules (especially around `Completed`, `Cancelled`, and `Returned` orders).
- Build a modular, non-destructive extraction, inspection, cleaning, and validation pipeline (`main.py`).
- Compute accurate time-series, product, category, and regional metrics alongside grounded, rule-based insights (`src/kpi.py`, `src/analysis.py`, `src/insights.py`).
- Provide an interactive executive analytics dashboard (`dashboard/app.py`) with dynamic filtering and on-demand report exports.
- Automate weekly report generation, verification, logging, and artifact retention via `scripts/run_weekly_pipeline.py` and GitHub Actions (`.github/workflows/weekly_report.yml`).

---

## 4. Key Features

- **Flexible Ingestion (Local + Sheets/API):** Supports `.csv`, `.xlsx`, `.xls`, published Google Sheets CSV URLs, and JSON APIs (`--source-url` / `NEXLEVR_DATA_URL`) while preserving `data/raw/sales.csv` untouched.
- **Business-Rule Validation:** Enforces valid dates, positive integer quantities, positive prices, reconciled `total_sales`, and unique `order_id`s on `sales_cleaned.csv`.
- **Consistent Weekly Calendar:** Strict Monday–Sunday reporting weeks with safe Week-over-Week (`WoW`) calculations that handle zero or missing prior-week baselines.
- **Interactive Streamlit Dashboard + Live GitHub Pages Site:** Local interactive Streamlit dashboard (`dashboard/app.py`) plus an automatically refreshed GitHub Pages web dashboard (`https://229003021-spec.github.io/Nexlevr_1/`).
- **Executive PDF & CSV Reports:** ReportLab PDFs (with embedded Matplotlib charts) saved in `reports/pdf/` and structured CSVs saved in `reports/csv/`, protected against accidental overwrites.
- **Automated Monday Scheduling & Logging:** GitHub Actions cron + `workflow_dispatch`, structured Python logging (`logs/weekly_pipeline.log`), report validation, and 90-day artifact uploads.

---

## 5. System Architecture

```text
data/raw/sales.csv  (Untouched Raw Source)
       │
       ▼  Day 2: main.py / src/extract.py -> inspect_data.py -> clean.py
data/processed/sales_cleaned.csv  (Validated 740 Orders x 13 Columns)
       │
       ├──► Day 3: src/kpi.py + src/analysis.py + src/insights.py
       │         ├── data/processed/kpi_summary.json
       │         ├── data/processed/weekly_analysis.csv
       │         ├── data/processed/product_analysis.csv
       │         └── data/processed/region_analysis.csv
       │
       ├──► Day 4: dashboard/app.py  (Streamlit + Plotly Dashboard)
       │         └── Dynamic KPIs, Filters, Charts, Tables & Report Downloads
       │
       └──► Day 5–6: scripts/run_weekly_pipeline.py + src/report_generator.py
                 ├── reports/pdf/weekly_report_<YYYY-MM-DD>.pdf
                 ├── reports/csv/weekly_kpi_<YYYY-MM-DD>.csv
                 ├── reports/csv/weekly_product_analysis_<YYYY-MM-DD>.csv
                 ├── reports/csv/weekly_region_analysis_<YYYY-MM-DD>.csv
                 ├── reports/csv/weekly_sales_data_<YYYY-MM-DD>.csv
                 └── logs/weekly_pipeline.log  (Uploaded by GitHub Actions)
```

---

## 6. Technology Stack

- **Language:** Python 3.12 / 3.13
- **Data Processing & Analysis:** `pandas`, `numpy`, `openpyxl`
- **Dashboard & Visualization:** `streamlit`, `plotly`
- **Automated PDF & Chart Generation:** `reportlab`, `matplotlib`, `pypdf`
- **Automated Testing:** `pytest`
- **CI/CD & Scheduling:** GitHub Actions

---

## 7. Dataset Information

- **Raw File:** `data/raw/sales.csv` (`765` rows x `11` columns, 100% synthetic with fixed seed `42`; zero real-world customer records mixed in).
- **Cleaned Output:** `data/processed/sales_cleaned.csv` (`740` validated orders x `13` columns).
- **Status Breakdown:** `653` `Completed`, `56` `Cancelled`, `31` `Returned`.
- **Date Range:** `2026-08-06` to `2026-12-03` (~17 weeks across 24 SKUs, 5 categories, and 4 named regions).

See [docs/business_context.md](docs/business_context.md), [docs/dataset_documentation.md](docs/dataset_documentation.md), and [docs/data_dictionary.md](docs/data_dictionary.md) for full details.

---

## 8. Data Processing Workflow

1. **Extract (`src/extract.py`):** Reads CSV/Excel into Pandas and verifies non-empty schema.
2. **Inspect (`src/inspect_data.py`):** Profiles missing values, duplicates, dtypes, unique values, numeric anomalies, and parseable date bounds.
3. **Clean & Validate (`src/clean.py`):**
   - Drops `15` exact duplicate rows (`keep="first"`).
   - Trims whitespace and normalizes categories, regions, statuses, and payment aliases (`COD` -> `Cash on Delivery`, `upi` -> `UPI`, `NetBanking` -> `Net Banking`).
   - Imputes `customer_id` -> `"UNKNOWN"` and `region`/`payment_method` -> `"Unknown"`.
   - Parses `YYYY-MM-DD`, `YYYY/MM/DD`, and `DD-MM-YYYY` safely; drops `3` invalid/missing date rows and `7` non-numeric/non-positive quantity or price rows.
   - Recomputes `8` missing and `6` mismatched `total_sales` values (`quantity_sold * unit_price`).
   - Retains `Cancelled` and `Returned` orders with `is_revenue_valid=False` and `net_revenue=0.0`.
   - Reloads `sales_cleaned.csv` to verify persistence integrity.

---

## 9. KPI Calculations

All realized revenue and demand KPIs evaluate `Completed` orders (`is_revenue_valid == True`) and deduplicate `order_id`s via `nunique()`:

| KPI | Formula / Rule | Full-Dataset Baseline |
| :--- | :--- | :--- |
| **Total Revenue** | $\sum \text{net\_revenue}$ (`Completed` orders) | `\$107,826.02` |
| **Total Orders** | Unique `order_id` count (`Completed` orders) | `653` (`740` gross) |
| **Total Quantity Sold** | $\sum \text{quantity\_sold}$ (`Completed` orders) | `1,176` units |
| **Average Order Value (AOV)** | $\text{Total Revenue} / \text{Total Orders}$ | `\$165.12` |
| **Best-Selling Product** | #1 product by units sold (`Completed`) | `Wireless Noise-Canceling Headphones` (`75` units) |
| **Top Category** | #1 category by net revenue | `Electronics` (`\$37,662.09`, `34.9%`) |
| **Region-Wise Revenue** | Net revenue grouped by `region` | `North` (`\$29,525.46`) leads |
| **Total Known Customers** | Unique `customer_id != "UNKNOWN"` (`Completed`) | `254` |
| **WoW Revenue Growth** | $\frac{\text{Current Week} - \text{Previous Week}}{\text{Previous Week}} \times 100$ | Returns `None` (`N/A`) when baseline is `0` or missing |

---

## 10. Dashboard Preview

Launch the interactive dashboard locally with `python -m streamlit run dashboard/app.py` (default `http://localhost:8501`). The UI features:
- Top 5 KPI cards with WoW deltas
- Sidebar filters (Order Date Range, Product Category, Region, Product, Order Status, Reset Filters)
- Tabs for **Sales Performance**, **Product & Category Analysis**, **Regional Performance**, **Business Insights & Data**, and **Weekly Report Generator**

*(No static screenshots are committed to the repository; the dashboard renders live from `data/processed/sales_cleaned.csv`.)*

---

## 11. Weekly Automation Explanation

`scripts/run_weekly_pipeline.py` orchestrates the complete 10-stage workflow:
1. Extract raw data -> 2. Inspect raw quality -> 3. Clean, validate & save `sales_cleaned.csv` -> 4. Run Day 3 analysis (`kpi_summary.json`, `weekly_analysis.csv`, `product_analysis.csv`, `region_analysis.csv`) -> 5. Exclude future-dated orders (`order_date > reference_date`) & resolve the Monday–Sunday reporting week -> 6. Calculate reporting-week KPIs -> 7. Generate business insights -> 8. Build PDF report (`reports/pdf/`) -> 9. Export CSV reports (`reports/csv/`) -> 10. Validate generated PDF/CSV files and write structured logs to `logs/weekly_pipeline.log`.

**Reporting Period Convention:**
- Every week spans **Monday (`weekday=0`) through Sunday (`weekday=6`)**.
- In scheduled mode, the pipeline targets the **most recently completed Monday–Sunday calendar week** prior to the execution date. If that week contains zero transactions (e.g., running later on historical demo data) and `--strict-calendar-week` is not set, it logs a warning and falls back to the latest available week with transactions.
- Manual runs can pass `--week-start YYYY-MM-DD` or `--reporting-date YYYY-MM-DD`.
- Duplicate generation for an already-reported week is skipped automatically unless `--force` is passed (which writes `_v2`, `_v3`, etc., without overwriting prior reports).

---

## 12. Report Generation Details

Generated files are organized cleanly under `reports/`:
- **PDF Report:** `reports/pdf/weekly_report_<YYYY-MM-DD>.pdf` (contains NEXLEVR branding, reporting period, executive summary, KPI comparison table, weekly trend & category/region Matplotlib charts, daily/product/regional tables, automated insights, and generation timestamp)
- **CSV Exports:**
  - `reports/csv/weekly_kpi_<YYYY-MM-DD>.csv`
  - `reports/csv/weekly_product_analysis_<YYYY-MM-DD>.csv`
  - `reports/csv/weekly_region_analysis_<YYYY-MM-DD>.csv`
  - `reports/csv/weekly_sales_data_<YYYY-MM-DD>.csv`

---

## 13. Installation Instructions

```bash
cd Nexlevr_1
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS / Linux:
source .venv/bin/activate

pip install -r requirements.txt
```

---

## 14. Local Execution Instructions

```bash
# Day 2: Extract, inspect, clean, and validate raw data
python main.py

# Day 3: Run business analysis and regenerate data/processed/ outputs
python -m src.analysis

# Day 4: Launch interactive Streamlit dashboard
python -m streamlit run dashboard/app.py

# Day 5: Generate PDF + CSV report bundle for a specific week
python -m src.report_generator --week-start 2026-11-23

# Day 6: Run complete automated weekly pipeline with logging (optional --source-url & --build-site)
python scripts/run_weekly_pipeline.py --build-site
# Optional flags:
python scripts/run_weekly_pipeline.py --week-start 2026-11-23 --force --build-site
python scripts/run_weekly_pipeline.py --source-url "https://example.com/sales.csv" --build-site
```

---

## 15. GitHub Actions Scheduling & Live Website

The workflow [`.github/workflows/weekly_report.yml`](.github/workflows/weekly_report.yml) automates weekly execution and live GitHub Pages publishing:

- **Scheduled Trigger:** `cron: "30 2 * * 1"` — runs every **Monday at 02:30 UTC**, which corresponds to **08:00 AM IST (UTC+05:30)**.
- **Manual & Push Triggers:** Supports `workflow_dispatch` (with optional `week_start`, `reporting_date`, `force_regenerate`) and updates automatically on pushes to `main`.
- **Remote Data Pull (Optional):** Configure a repository variable `NEXLEVR_DATA_URL` (e.g., published Google Sheets CSV URL or REST API endpoint); otherwise it falls back cleanly to `data/raw/sales.csv`.
- **Quality Gate, Artifacts & Live Website:** Runs `pytest -v`, executes `scripts/run_weekly_pipeline.py --build-site`, uploads PDF/CSV/log artifacts (`retention-days: 90`), and deploys `site/` to GitHub Pages at **`https://229003021-spec.github.io/Nexlevr_1/`**.

**To activate & monitor on GitHub:**
1. Push the repository changes to the `main` branch on GitHub.
2. Open the repository's **Actions** tab and enable workflows if prompted.
3. Click **Automated Weekly Business Report Pipeline** -> **Run workflow** to test manually, or inspect Monday scheduled runs and download artifacts from the run summary page.

---

## 16. Testing Instructions

Run the automated `pytest` suite covering extraction, cleaning, KPIs, analysis, insights, report generation, and the end-to-end weekly pipeline + dashboard:

```bash
python -m pytest -v
```

See [docs/demo_guide.md](docs/demo_guide.md) for a 3–5 minute internship/portfolio demonstration walkthrough.

---

## 17. Deployment Instructions (Streamlit Community Cloud)

The repository is configured for Streamlit Community Cloud via [.streamlit/config.toml](.streamlit/config.toml), [requirements.txt](requirements.txt), relative project-root path resolution in [dashboard/app.py](dashboard/app.py), and committed `data/processed/sales_cleaned.csv`.

1. Push all committed changes to your GitHub `Nexlevr_1` repository (`main` branch).
2. Sign in to [share.streamlit.io](https://share.streamlit.io) with your GitHub account.
3. Click **New app**, select repository `229003021-spec/Nexlevr_1`, branch `main`, and main file path `dashboard/app.py`.
4. Click **Deploy** and verify the live public URL loads KPI cards, charts, filters, and report downloads cleanly.

---

## 18. Repository Structure

```text
Nexlevr_1/
│
├── .github/workflows/weekly_report.yml
├── .streamlit/config.toml
├── data/
│   ├── raw/sales.csv
│   └── processed/
│       ├── sales_cleaned.csv
│       ├── kpi_summary.json
│       ├── weekly_analysis.csv
│       ├── product_analysis.csv
│       └── region_analysis.csv
├── docs/
│   ├── business_context.md
│   ├── dataset_documentation.md
│   ├── data_dictionary.md
│   └── demo_guide.md
├── src/
│   ├── __init__.py
│   ├── extract.py
│   ├── inspect_data.py
│   ├── clean.py
│   ├── kpi.py
│   ├── analysis.py
│   ├── insights.py
│   └── report_generator.py
├── dashboard/app.py
├── scripts/run_weekly_pipeline.py
├── tests/
│   ├── conftest.py
│   ├── test_extract.py
│   ├── test_clean.py
│   ├── test_kpi.py
│   ├── test_analysis.py
│   ├── test_report_generator.py
│   └── test_weekly_pipeline.py
├── reports/
│   ├── pdf/.gitkeep
│   └── csv/.gitkeep
├── main.py
├── requirements.txt
├── .gitignore
└── README.md
```

---

## 19. Future Improvements

- Connect extraction directly to live SQL databases or cloud object storage (S3/GCS) instead of local CSV files.
- Add optional email/Slack webhook notifications using GitHub Secrets when weekly reports are ready or when cancellation/return thresholds spike.
- Add automated data drift and anomaly alerting across historical weekly baselines.
