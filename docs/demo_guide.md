# Project Demonstration Guide (3–5 Minutes)

Use this structured walkthrough when presenting **Nexlevr_1 – Automated Weekly Business Reporting Pipeline** for internship evaluation or portfolio review.

---

## Suggested 4-Minute Demo Flow

### Minute 0:00 – 0:45 | Business Problem & Why Automation Matters
- **Context:** NexLevr Retail sells 24 SKUs across 5 categories and 4 regions (`North`, `South`, `East`, `West`).
- **Problem:** Raw transactional exports (`data/raw/sales.csv`) contain duplicate rows, mixed date formats, inconsistent casing/aliases, missing values, and invalid quantities/prices. Manual weekly spreadsheet reconciliation is slow and error-prone.
- **Value of Automation:** Eliminates manual prep, enforces consistent KPI rules every week, and delivers executive PDF/CSV reports plus a live dashboard on a predictable Monday cadence.

### Minute 0:45 – 1:45 | Extraction, Cleaning & KPI Rules (`main.py`, `src/`)
- Show `src/extract.py` (CSV/Excel ingestion without modifying raw files) and `src/inspect_data.py` (data quality profiling).
- Explain `src/clean.py`: removes `15` exact duplicates, parses `YYYY-MM-DD`/`YYYY/MM/DD`/`DD-MM-YYYY` safely, imputes non-critical missing fields, drops `10` invalid date/qty/price records, recomputes/corrects `total_sales`, and **retains `Cancelled` (`56`) and `Returned` (`31`) orders** with `is_revenue_valid=False` and `net_revenue=0.0` so operational rates stay visible.
- Explain `src/kpi.py` & `src/analysis.py`: strict Monday–Sunday weeks, deduplicated `order_id` counts, `Completed`-only realized revenue (`\$107,826.02`), and safe Week-over-Week (`WoW`) growth handling zero/missing baselines.

### Minute 1:45 – 2:45 | Interactive Dashboard (`dashboard/app.py`)
- Run `python -m streamlit run dashboard/app.py`.
- Show the 5 top KPI cards with WoW deltas, demonstrate sidebar filtering (e.g. selecting `North` region -> updates KPIs, charts, insights, and tables immediately), and click **Reset Filters**.
- Walk through the **Sales Performance**, **Product & Category Analysis**, **Regional Performance**, and **Business Insights** tabs.

### Minute 2:45 – 3:45 | Automated PDF/CSV Reports & GitHub Actions
- Open the **Weekly Report Generator** tab (or run `python scripts/run_weekly_pipeline.py --week-start 2026-11-23`).
- Open the generated PDF in `reports/pdf/weekly_report_2026-11-23.pdf` to highlight NEXLEVR branding, executive summary, KPI comparison table, charts, and rule-based insights.
- Show `.github/workflows/weekly_report.yml`: runs `pytest -v` + `scripts/run_weekly_pipeline.py` automatically every Monday at `02:30 UTC` (`08:00 AM IST`), supports manual `workflow_dispatch`, logs to `logs/weekly_pipeline.log`, and uploads PDF/CSV artifacts with 90-day retention.

### Minute 3:45 – 4:15 | Quality Assurance & Close
- Run `python -m pytest -v` to demonstrate unit, edge-case, reconciliation, and dashboard integration tests passing cleanly.
