<p align="center">
  <img src="web/logo.svg" width="52" height="52" alt="Nexchain AI logo" />
</p>

<h1 align="center">NEXCHAIN AI</h1>

<p align="center">
  Supply chain analytics, delivery-risk modeling, demand forecasting, and order-level profitability analysis<br/>
  built on <strong>DataCo Smart Supply Chain</strong> (180,519 line items · 65,752 orders · Jan 2015 – Jan 2018).
</p>

<p align="center">
  <a href="https://github.com/shanushekhawat7773-blip/NEXCHAIN-AI/actions/workflows/ci.yml"><img src="https://github.com/shanushekhawat7773-blip/NEXCHAIN-AI/actions/workflows/ci.yml/badge.svg" alt="CI" /></a>
  <img src="https://img.shields.io/badge/Python-3.12%20%7C%203.13-0B1528?style=flat-square&logo=python&logoColor=white" alt="Python" />
  <img src="https://img.shields.io/badge/FastAPI-REST%20API-0D9488?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/XGBoost-0.786%20AUC-2563EB?style=flat-square" alt="XGBoost" />
  <img src="https://img.shields.io/badge/Bandit-0%20Issues-16A34A?style=flat-square" alt="Bandit" />
  <img src="https://img.shields.io/badge/License-MIT-475569?style=flat-square" alt="MIT License" />
</p>

---

## Preview

<p align="center">
  <img src="docs/screenshots/overview-dark.png" alt="NEXCHAIN AI Supply Chain Overview" width="100%" />
</p>

<p align="center">
  <img src="docs/screenshots/analytics-charts.png" alt="NEXCHAIN AI Shipping Mode, Delivery Status, Regions, and Category Profit Breakdown" width="100%" />
</p>

---

## Key Analytical Findings

| Area | Verified Result |
|---|---|
| **Dataset Scope** | **65,752** unique orders · **180,519** line items · 164 countries (normalized Spanish → English + ISO-3) |
| **Revenue & Profit** | **$36.78M** gross sales · **$33.05M** net revenue · **$3.97M** profit (**12.00%** net margin) |
| **Loss Exposure** | **13,909** loss-making orders (**21.15%**) · **33,784** loss-making items (**-$3.88M**) |
| **Delivery Reliability** | **57.29%** active late rate (excludes 7,754 `CANCELED`/`SUSPECTED_FRAUD` rows labeled `0` in raw CSV; raw all-rows: **54.83%**) |
| **Shipping SLA Root Cause** | **First Class** (1-day SLA): **100%** of active shipments took **2 days** · Second Class: ~80% late · Standard Class: ~40% late |
| **Champion Model (XGBoost)** | Unseen chronological test (`n = 23,287`): **ROC-AUC 0.7859 · PR-AUC 0.8640 · F1 0.7440 (tuned) · Brier 0.1724** |
| **Non-Linear Gain** | Beats Logistic Regression (`0.7590`) by **+0.0269 ROC-AUC** by learning intraday Same Day `order_hour` cutoffs |
| **SLA Ablation Check** | Removing shipping SLA features drops test ROC-AUC to **0.5203** |
| **Profit vs. Delay Check** | Welch t-test `p = 0.0573`, Pearson `r = -0.00456` — delays do not directly explain losses in this dataset |
| **Demand Forecasting** | Pre-Oct 2017 stable baseline (`seasonal_naive`): **WAPE 5.12% / MAPE 5.19%**; Oct 2017 catalog shift flagged (**26** `<24`-month categories excluded) |

---

## System Architecture

```mermaid
flowchart LR
    A["DataCo Raw CSV<br/>180,519 rows · 53 cols"] --> B["ETL Pipeline<br/>ingestion · validation · cleaning"]
    B --> C["Parquet Store<br/>Columnar Analytics"]
    B --> D["SQLite / PostgreSQL<br/>6 Tables · 9 SQL Views"]
    C --> E["ML Pipeline<br/>LR · RF · XGBoost · LightGBM + SHAP"]
    C --> F["Forecasting Engine<br/>SNaive · MA · ETS · SARIMA"]
    D --> G["FastAPI REST API<br/>Rate Limit · Auth · CSP · SHA-256"]
    E --> G
    F --> G
    G --> H["Web App (9 Views)<br/>Chart.js · Light/Dark · Ctrl+K"]
    D --> I["Power BI Exports<br/>Star Schema + DAX"]
```

Detailed design notes: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) · [`sql/analytical_views.sql`](sql/analytical_views.sql) · [`docs/DATA_DICTIONARY.md`](docs/DATA_DICTIONARY.md)

---

## Model Evaluation (Chronological Test Set · `n = 23,287`)

Train: `2015–2016` (`119,880`) · Validation: `H1 2017` (`29,598`) · Test: `Jul 2017 – Jan 2018` (`23,287`). All post-order outcome and realized profit columns are excluded from features.

| Model | Val ROC-AUC | Test ROC-AUC | Test PR-AUC | F1 (0.50) | F1 (Tuned) | Brier Score |
|---|---:|---:|---:|---:|---:|---:|
| **XGBoost (Champion)** | **0.7665** | **0.7859** | **0.8640** | **0.7206** | **0.7440** | **0.1724** |
| LightGBM | 0.7662 | 0.7857 | 0.8642 | 0.7211 | 0.7437 | 0.1726 |
| Random Forest | 0.7655 | 0.7843 | 0.8639 | 0.7199 | 0.7434 | 0.1731 |
| Logistic Regression (Baseline) | 0.7367 | 0.7590 | 0.8464 | 0.6911 | 0.7318 | 0.1859 |
| SLA-Ablated LR (no SLA feats) | — | **0.5203** | 0.5891 | — | — | 0.2444 |

**Calibration by Shipping Mode (Test Set):** First Class `99.98%` pred vs `100.00%` actual · Same Day `55.84%` vs `55.88%` · Second Class `80.45%` vs `81.02%` · Standard Class `40.69%` vs `39.08%`.

---

## Application Modules

Served directly by FastAPI at `http://127.0.0.1:8000/` (with light/dark themes, `Ctrl+K` command navigation, and print-ready PDF styles):

1. **Overview** — Cross-filtered KPIs (region, shipping mode, category, segment) and monthly trend charts.
2. **Order Explorer** — Search, filter (`Loss-Making` / `Late Item`), sort, paginate 65,752 orders, and export formula-safe CSV.
3. **Delivery Risk** — Checkout risk estimator with radial SVG gauge, local SHAP breakdown, benchmark curves, and **Compare All 4 Modes** counterfactual SLA simulator.
4. **Explainability** — Grouped SHAP importance share, signed log-odds impact, and mode calibration diagnostics.
5. **Profitability** — Leakage Score rankings, product revenue-vs-margin scatter, discount bands, correlation checks, and illustrative recovery scenarios.
6. **Forecasting** — Pre-Oct 2017 stable vs. full-history comparison, category forecasts with 80% prediction intervals, seasonality index, and short-history exclusions.
7. **Regional Network** — Market KPIs, 23-region risk-vs-margin quadrant, `Region × Mode` matrix, and ISO-3 country table.
8. **Assistant** — Grounded natural-language queries over allowlisted SQL views and model artifacts with prompt-injection guards (no API key required).
9. **Recommendations** — Priority-filtered operational actions with metrics, impact, and explicit evidence caveats.

*(An optional Streamlit mirror is also included at `app/main.py`.)*

---

## Quickstart

### 1. Install & Prepare Data

```bash
python -m venv .venv
source .venv/bin/activate        # Windows PowerShell: .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env
```

Download `DataCoSupplyChainDataset.csv` and `DescriptionDataCoSupplyChain.csv` into `data/raw/`:
- Primary source: [Mendeley Data — DOI `10.17632/8gx2fvg2k6.5`](https://data.mendeley.com/datasets/8gx2fvg2k6/5) (Constante, Silva & Pereira, 2019)
- Verified Kaggle mirror: `shashwatwork/dataco-smart-supply-chain-for-big-data-analysis` (**CC0: Public Domain**)

### 2. Run Pipelines

```bash
python scripts/run_pipeline.py      # Ingestion, validation, cleaning -> Parquet + SQLite (9 views)
python scripts/run_training.py      # Chronological ML training + SHAP + SHA-256 checksum
python scripts/run_forecasting.py   # Monthly demand forecasting & backtesting
python scripts/export_powerbi.py    # Star-schema CSVs & Excel workbook for Power BI
```

### 3. Run Application

```bash
# FastAPI + Web App (http://127.0.0.1:8000/ | Swagger: http://127.0.0.1:8000/docs)
uvicorn api.main:app --host 127.0.0.1 --port 8000

# Optional Docker deployment
docker compose up --build

# Optional Streamlit interface
streamlit run app/main.py
```

### 4. Verify Tests & Security

```bash
pytest -v                                                    # 42 tests (unit, SQL parity, security, UI)
bandit -r src api app -ll -q                                 # SAST scan (0 High/Medium/Low)
ruff check src api app tests --select E,F,W,I --ignore E501  # Lint check
```

---

## Engineering & Security Highlights

- **Zero Dynamic SQL Identifiers:** Bound SQLAlchemy parameters and static allowlist query maps across API and analytics layers.
- **API Defense-in-Depth:** Pydantic v2 validation, constant-time `hmac.compare_digest` API key auth, OWASP security headers, CSP, 64 KB body cap (`413`), and sliding-window rate limiter (`429`).
- **Model Integrity:** SHA-256 digest verified with `hmac.compare_digest` prior to `joblib.load()`.
- **CSV & Copilot Safety:** Formula-injection neutralization on CSV exports; prompt-injection guardrails and zero arbitrary SQL/code execution in Assistant.
- **Non-Root Container:** `Dockerfile` runs as `nexchain`, aligned `CMD`/`HEALTHCHECK` on `${PORT:-8000}`.
- **Performance:** Cached engine pool, 60s KPI TTL cache (`1,929 ms` → `16 ms` API `/kpis`), cached in-memory order ledger (`>10 s` → `92.6 ms`), and cached SHAP `TreeExplainer` (`406 ms` → `140 ms`).

---

## Documentation

| Document | Contents |
|---|---|
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | System diagram, layer boundaries, and design decisions |
| [`docs/DATA_DICTIONARY.md`](docs/DATA_DICTIONARY.md) | Schema audit, anomalies, and ML leakage governance |
| [`docs/BUSINESS_CASE_STUDY.md`](docs/BUSINESS_CASE_STUDY.md) | Findings, SLA mismatch analysis, and scenario framing |
| [`docs/INTERVIEW_DEMO_SCRIPT.md`](docs/INTERVIEW_DEMO_SCRIPT.md) | 5-minute technical walkthrough guide |
| [`docs/SECURITY.md`](docs/SECURITY.md) | OWASP controls, Bandit & `pip-audit` results, backup/restore runbook |
| [`docs/VERIFICATION_REPORT.md`](docs/VERIFICATION_REPORT.md) | Full test matrix, parity verification, and latency benchmarks |
| [`powerbi/POWER_BI_GUIDE.md`](powerbi/POWER_BI_GUIDE.md) | Star-schema relationships, layout, and DAX measures |

---

## Limitations

- DataCo lacks carrier names, origin warehouse IDs, package weight, distance, weather, customs codes, and direct delay-penalty costs (ablation AUC `0.5203` highlights the value of adding telemetry).
- The October 2017 catalog shift limits continuous forecasting to 24 of 50 categories (`>= 24` months).
- In-memory rate limiting and SQLite suit single-node deployments; switch to Redis + PostgreSQL + TLS reverse proxy + OAuth2/JWT for multi-tenant production.
- Two upstream dependency advisories (`lightgbm 4.7.0`, `pillow 13.0.0`) currently have no published fix versions; details and mitigations are tracked in [`docs/SECURITY.md`](docs/SECURITY.md).

## License

MIT — see [`LICENSE`](LICENSE). Dataset licensed under **CC0: Public Domain**.
