# NEXCHAIN AI — Predictive Supply Chain Intelligence Platform

**Enterprise-grade supply chain analytics, leakage-free delivery risk forecasting, profit leakage intelligence, time-series demand forecasting, SHAP explainability, FastAPI backend, Power BI exports, and safe AI Supply Chain Copilot.**

Built end-to-end on the verified **DataCo Smart Supply Chain** dataset (**180,519 order line items · 65,752 unique orders · Jan 2015 – Jan 2018**).

---

## Business Problem

Global supply chain operators struggle with two linked questions: **why deliveries miss promised SLAs** and **where profitability leaks across orders, categories, and regions**. NEXCHAIN AI answers all 12 core supply chain business questions using rigorous data engineering, SQL analytics, chronological machine learning, statistical hypothesis testing, and transparent business recommendations — **never inventing KPIs, savings, or causality**.

---

## Key Verified Findings

| Metric / Finding | Verified Result |
|---|---|
| **Orders / Line Items** | **65,752** unique orders / **180,519** line items |
| **Gross Sales / Net Revenue** | **$36.78M** gross / **$33.05M** net (after **$3.73M** discounts) |
| **Net Profit / Margin** | **$3.97M** (**12.00%** net margin) |
| **Loss-Making Exposure** | **13,909** orders (**21.15%**) / **33,784** items (**18.71%**) · **-$3.88M** total loss |
| **Active Late Delivery Rate** | **57.29%** (excl. 7,754 canceled/fraud rows; raw all-rows rate: **54.83%**) |
| **Shipping Mode SLA Mismatch** | **First Class** (1-day SLA): **100% active orders took 2 days** · **Second Class**: ~80% late · **Standard Class**: ~40% late |
| **Champion ML Model (XGBoost)** | Unseen future test set (`n=23,287`): **ROC-AUC 0.7859 · PR-AUC 0.8640 · F1 0.7440 (tuned) · Brier 0.1724** |
| **Baseline Comparison** | Beats Logistic Regression (`0.7590`) by **+0.0269 ROC-AUC** via intraday Same Day `order_hour` cutoff signal |
| **SLA Ablation Proof** | Removing shipping SLA features drops ROC-AUC to **0.5203** |
| **Profit vs. Delay Causality** | Welch t-test `p = 0.0573`, Pearson `r = -0.00456` → delays do **not** directly explain losses in this dataset |
| **Demand Forecasting** | Stable pre-Oct 2017 baseline (`seasonal_naive`): **WAPE 5.12% / MAPE 5.19%**; Oct 2017 catalog shift flagged explicitly (**26** short-history categories excluded) |

---

## Dataset Source & License

- **Official Primary Source:** [Mendeley Data — DataCo Smart Supply Chain for Big Data Analysis](https://data.mendeley.com/datasets/8gx2fvg2k6/5) (Constante, Silva & Pereira, 2019 · DOI: `10.17632/8gx2fvg2k6.5`)
- **Verified Kaggle Mirror:** `shashwatwork/dataco-smart-supply-chain-for-big-data-analysis` (**CC0: Public Domain**)
- *Source verification note:* `shashwatnegi25/dataco-smart-supply-chain-for-big-data-analysis` returned HTTP 404 when checked.

Place `DataCoSupplyChainDataset.csv` and `DescriptionDataCoSupplyChain.csv` in `data/raw/` before running the ETL pipeline.

---

## Architecture & Tech Stack

See full Mermaid diagram and design rationale in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

- **Data Engineering:** Python 3.12/3.13, Pandas, NumPy, PyArrow, SQLAlchemy
- **Storage & SQL Analytics:** SQLite (default) / PostgreSQL-ready · 6 normalized star-schema tables + 9 analytical SQL views ([`sql/analytical_views.sql`](sql/analytical_views.sql))
- **ML & Explainability:** Scikit-learn, XGBoost, LightGBM, SHAP (`TreeExplainer`), Joblib
- **Time-Series Forecasting:** Statsmodels (Holt-Winters ETS, SARIMA), Seasonal Naive, Moving Average
- **Backend API:** FastAPI, Uvicorn, Pydantic v2 (parameterized queries, input bounds, optional `X-API-Key`)
- **Interactive UI:** Streamlit (8-page dark-navy & crisp-white enterprise app) + Plotly
- **BI Deliverables:** Star-schema CSVs, Excel workbook, DAX measures ([`powerbi/`](powerbi/POWER_BI_GUIDE.md))
- **Testing & Deployment:** Pytest, Dockerfile, `docker-compose.yml`

---

## Quickstart Installation & Execution

```bash
# 1. Create virtual environment & install dependencies
python -m venv .venv
source .venv/bin/activate   # Windows PowerShell: .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 2. Configure environment (optional — works locally with zero API keys)
cp .env.example .env

# 3. Run full ETL pipeline (CSV -> validation -> cleaning -> Parquet + SQLite + 9 SQL views)
python scripts/run_pipeline.py

# 4. Train & evaluate ML models chronologically + compute SHAP explanations
python scripts/run_training.py

# 5. Run demand forecasting engine (global & eligible >=24-month categories)
python scripts/run_forecasting.py

# 6. Export Power BI star-schema CSVs & Excel summary workbook
python scripts/export_powerbi.py

# 7. Run automated test suite
python -m pytest -v
```

### Launch Services

```bash
# Start FastAPI + Ultra-Fast Aesthetic Web Control Tower (http://127.0.0.1:8000/)
# Swagger API docs at http://127.0.0.1:8000/docs
uvicorn api.main:app --host 127.0.0.1 --port 8000

# Optional: Start Streamlit Dashboard (http://localhost:8501)
streamlit run app/main.py
```

Or run both services with Docker:

```bash
docker compose up --build
```

---

## 9 Interactive Application Views (`http://127.0.0.1:8000/`)

Custom **Nexchain AI** Swiss-minimalist brand identity ([`web/logo.svg`](web/logo.svg)), Daylight & Midnight theme toggle, **`Ctrl+K` Command Palette**, Print/PDF Executive Brief, and fast zero-build Chart.js frontend served directly by FastAPI (plus optional Streamlit mirror at `app/main.py`):

1. **Executive Control Tower** — Dynamic KPIs with micro-progress bars & cross-filters (region, mode, category, segment).
2. **Order-Level P&L Explorer** — Fast search, filter (`Loss-Making` / `Late Item`), sort, and pagination across all 65,752 orders with formula-injection-safe CSV export.
3. **AI Delivery Risk Prediction** — Chronological benchmark (LR, RF, XGBoost, LightGBM), ROC/PR/Calibration curves, SLA ablation, **live radial-gauge order risk scorer**, and one-click **Compare All 4 Modes** What-If SLA Simulator.
4. **Explainable AI (SHAP)** — Grouped business-attribute share, directional signed impacts, and shipping-mode diagnostics.
5. **Profit Leakage Intelligence** — Transparent Leakage Score, High-Sales/Low-Margin product scatter, discount impact, Welch t-test / Pearson checks, and clearly labeled estimated scenarios.
6. **Demand Forecasting Engine** — Stable pre-Oct 2017 vs. full-history switch, category forecasts with 80% prediction intervals, seasonality profiles, and excluded short-history chips.
7. **Regional Supply Chain Intelligence** — 5 market cards, 23-region risk-vs-margin quadrant, `Region × Shipping Mode` heatmap, and normalized ISO-3 countries table.
8. **AI Supply Chain Copilot** — Safe grounded natural-language assistant citing exact SQL views and artifacts (no arbitrary SQL, prompt-injection guardrail, no required API key).
9. **Business Recommendations Engine** — Priority-filterable evidence-based cards with findings, supporting metrics, impact, actions, and confidence caveats.

---

## Documentation & Portfolio Artifacts

- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — System architecture diagram & design decisions
- [`docs/DATA_DICTIONARY.md`](docs/DATA_DICTIONARY.md) — Schema audit, cleaning log & leakage governance
- [`docs/BUSINESS_CASE_STUDY.md`](docs/BUSINESS_CASE_STUDY.md) — Executive case study with verified findings
- [`docs/INTERVIEW_DEMO_SCRIPT.md`](docs/INTERVIEW_DEMO_SCRIPT.md) — 5-minute internship interview walkthrough
- [`docs/SECURITY.md`](docs/SECURITY.md) — OWASP security controls, Bandit & `pip-audit` results, DB backup/restore runbook
- [`docs/VERIFICATION_REPORT.md`](docs/VERIFICATION_REPORT.md) — Complete QA, test matrix, parity, and latency benchmark report
- [`powerbi/POWER_BI_GUIDE.md`](powerbi/POWER_BI_GUIDE.md) — Star schema, relationships & DAX measures
- [`sql/analytical_views.sql`](sql/analytical_views.sql) — Readable standalone SQL views

---

## Limitations & Future Improvements

- **Missing operational telemetry:** DataCo lacks carrier names, origin warehouses, package weight, distance, weather, and customs codes; adding these is required to push predictive power beyond SLA configuration (ablation AUC `0.5203`).
- **No direct delay-cost column:** Financial penalties/SLA credits are absent, so delay cost exposure is reported only as an illustrative scenario.
- **October 2017 assortment shift:** Limits time-series forecasting to 24 eligible categories (≥24 months); analog/hierarchical Bayesian priors could improve cold-start forecasting for new SKUs.
- **No native `.pbix` binary:** Power BI Desktop on Windows is required to save a `.pbix` file from the generated star-schema exports and DAX measures.
- **Future enhancements:** PostgreSQL deployment with Airflow/Prefect scheduled ingestion, MLflow model registry with drift monitoring, and real-time carrier webhook telemetry.
