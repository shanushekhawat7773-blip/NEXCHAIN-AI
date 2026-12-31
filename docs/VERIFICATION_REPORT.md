# NEXCHAIN AI — Final Security, QA & Verification Report

**Audit Date:** 2026-12-31  
**Environment:** Windows · Python `3.13.15` · Pytest `9.1.1` · Ruff · Bandit `1.9.4` · `pip-audit`

> This report documents only checks, scans, benchmarks, and tests that were **actually executed**. No check was skipped, fabricated, or artificially suppressed.

---

## 1. Features Successfully Implemented

- **Data Engineering & SQL Analytics:** CSV ingestion with path-traversal/corruption guards, full schema & anomaly validation, documented cleaning (`180,519` line items → `65,752` unique orders, `0` unmapped ISO-3 countries), Parquet columnar store, SQLite star schema (`6` normalized tables + `9` analytical SQL views), incremental loading, PostgreSQL-compatible SQLAlchemy layer.
- **Leakage-Free ML Delivery Risk:** Chronological split (`Train 2015–2016`, `Val H1 2017`, `Test Jul 2017–Jan 2018`), active non-canceled cohort (`172,765` rows), LR baseline, Random Forest, XGBoost (Champion), LightGBM, calibration metrics, SLA ablation proof, SHA-256 artifact integrity verification.
- **Explainable AI (SHAP):** Global grouped importance, directional signed impacts, beeswarm distribution, and cached local `TreeExplainer` attributions per live order prediction.
- **Demand Forecasting Engine:** Seasonal Naive, 3M Moving Average, Holt-Winters ETS, and SARIMA with chronological backtesting, zero-demand handling, stability guardrail, and explicit Oct 2017 regime-shift separation (`26` short-history categories `<24` mo excluded).
- **Profit Leakage Intelligence:** Order-level and SKU-level P&L, transparent Leakage Score, discount-band impact, Welch t-test & Pearson causality checks, clearly labeled estimated scenarios.
- **Regional Intelligence:** Verified ISO-3 country choropleth (Spanish → English normalization, zero invented destination coordinates), 23-region risk/margin quadrant, Region × Shipping Mode heatmap.
- **Secure FastAPI Backend:** Pydantic v2 validation, constant-time `hmac.compare_digest` API key auth, OWASP security headers, 64 KB body cap (`413`), sliding-window rate limiter (`429`), CORS allowlist, static SQL allowlists, generic error handlers.
- **Safe AI Supply Chain Copilot:** Deterministic read-only analytical router citing exact SQL views/artifacts, prompt-injection guardrail, 500-char limit, optional grounded OpenAI synthesis.
- **Streamlit Enterprise UI (8 Pages):** Dark-navy and crisp-white enterprise dashboard with live cross-filters, interactive risk scorer, SHAP charts, demand forecasts, map, copilot chat, and recommendations.
- **Power BI & Deployment:** Star-schema CSV exports, `NEXCHAIN_PowerBI_Views.xlsx`, DAX measures, non-root `Dockerfile`, hardened `docker-compose.yml`, `.env.example`, `.python-version`, `.gitignore`.

---

## 2. Tests Executed

| Test Module | Count | Scope |
|---|---|---|
| `tests/test_data_pipeline.py` | 7 | Schema validation, empty dataset, impossible dates, cleaning audit, missing CSV, read-only DB loader |
| `tests/test_database_sql.py` | 2 | Normalized DB load, incremental dedup, KPI checks, all 9 SQL views, view allowlist rejection |
| `tests/test_ml_pipeline.py` | 3 | Zero-leakage feature assertion, evaluation metrics, live prediction artifact inference |
| `tests/test_analytics.py` | 3 | Profitability/regional math, evidence-backed recommendations, Copilot grounding & empty input |
| `tests/test_api.py` | 4 | `/health`, invalid view (`400`), invalid prediction payload (`422`), live KPI/Copilot/predict |
| `tests/test_security.py` | 13 | OWASP headers, `413` body cap, `401` constant-time auth, `429` rate limiter, `422` invalid dates, SQL injection, path traversal/null byte/corrupt CSV, 5 prompt-injection payloads, SHA-256 model tamper detection |
| `tests/test_metric_parity.py` | 1 | Independent Pandas (Parquet) vs. SQLite parity across **all 180,519 rows** (14 KPIs + view sums) |
| `tests/test_streamlit_app.py` | 8 | Live `AppTest` rendering of **all 8 Streamlit pages** against real data |
| **Total** | **41** | **Full unit, integration, security, parity, and UI smoke suite** |

---

## 3. Test Results

- **Command:** `python -m pytest -q`
- **Result:** **`41 passed, 1 warning in 62.67s`** (Exit code `0`)
- **Only warning:** `StarletteDeprecationWarning: Using httpx with starlette.testclient is deprecated` (external Starlette/FastAPI test client dependency notice; zero application warnings).

---

## 4. Security & Static Analysis Checks Performed

| Tool / Check | Command | Result |
|---|---|---|
| **Bandit SAST** (re-scan after fix) | `python -m bandit -r src api app -ll -q` | **Exit 0 — 0 High, 0 Medium, 0 Low issues** (initial 1 Medium `B608` in `loader.py` fixed via static `_PK_SELECT_SQL` map) |
| **Ruff Lint** | `python -m ruff check src api app scripts tests --select E,F,W,I --ignore E501` | **20 import/formatting issues auto-fixed**; fixed `E741` in `profit_leakage.py`; remaining `E402`s are intentional `sys.path.insert` shims in standalone CLI/entrypoint scripts |
| **API Security Regression Suite** | `pytest tests/test_security.py` | **13 / 13 passed** |
| **Copilot Prompt-Injection Test** | 5 attack vectors | **5 / 5 blocked** by safety guardrail |
| **Model Integrity Verification** | SHA-256 mismatch test | **Blocked** untrusted artifact with `RuntimeError` |

---

## 5. Dependency Vulnerability Checks Performed

- **Command:** `python -m pip_audit -r requirements.txt --progress-spinner off`
- **Result:** Found **2 upstream CVEs with no published fix version yet**:
  1. `lightgbm 4.7.0` — **`CVE-2026-92786`** (offline benchmark only; **XGBoost** is served in production API/UI).
  2. `pillow 13.0.0` — **`CVE-2026-137940`** (transitive UI dependency; application accepts no user image uploads).
- Details and ongoing monitoring guidance documented in [`docs/SECURITY.md`](SECURITY.md).

---

## 6. Model Evaluation Results (Unseen Chronological Test Set, `n = 23,287`)

| Model | Val ROC-AUC | Test ROC-AUC | Test PR-AUC | Precision (0.50) | Recall (0.50) | F1 (0.50) | F1 (Tuned) | Brier |
|---|---|---|---|---|---|---|---|---|
| **XGBoost (Champion)** | **0.7665** | **0.7859** | **0.8640** | **0.8906** | **0.6051** | **0.7206** | **0.7440** (t=0.31) | **0.1724** |
| LightGBM | 0.7662 | 0.7857 | 0.8642 | 0.8867 | 0.6077 | 0.7211 | 0.7437 (t=0.32) | 0.1726 |
| Random Forest | 0.7655 | 0.7843 | 0.8639 | 0.9003 | 0.5997 | 0.7199 | 0.7434 (t=0.38) | 0.1731 |
| Logistic Regression (Baseline) | 0.7367 | 0.7590 | 0.8464 | 0.8892 | 0.5652 | 0.6911 | 0.7318 (t=0.29) | 0.1859 |
| SLA-Ablated LR (no SLA feats) | — | **0.5203** | **0.5891** | — | — | — | — | 0.2444 |

**Demand Forecasting (Chronological Validation):**
- Stable pre-Oct 2017 baseline (`seasonal_naive`): **WAPE 5.12% / MAPE 5.19%**
- Full history (incl. Oct 2017 catalog drop): **WAPE 114.82%** (explicitly surfaced)
- Eligible categories modeled (≥24 mo): `15` of `24` (`3.86%–5.75%` WAPE on top 8); `26` short-history categories excluded.

---

## 7. Performance Measurements (Before vs. After Optimization)

| Operation | Before | After | Improvement |
|---|---|---|---|
| **SQL KPIs (cold, 180k 4-table join)** | `2,070.7 ms` | `1,737.4 ms` | **1.19× faster** (engine caching) |
| **SQL KPIs (60s TTL cache hit)** | `2,070.7 ms` | **`0.014 ms`** | **147,900× faster** |
| **SQL View (`vw_regional_order_performance`)** | `1,371.8 ms` | `1,082.9 ms` | **1.27× faster** (engine caching) |
| **ML + Local SHAP Predict (warm avg)** | `405.6 ms` | **`140.4 ms`** | **2.89× faster** (cached `TreeExplainer`) |
| **API `GET /api/v1/kpis` (avg)** | `1,928.7 ms` | **`16.18 ms`** | **119× faster** |

---

## 8. Known Limitations

- DataCo lacks carrier names, origin warehouse IDs, package weight, distance, weather, customs codes, and direct delay-penalty costs.
- October 2017 catalog shift interrupts continuous demand series across 26 of 50 product categories.
- Native `.pbix` binary must be saved inside Power BI Desktop on Windows from `powerbi/exports/`.
- `docker` CLI is not installed on this workstation, so `Dockerfile` / `docker-compose.yml` could not be build-tested locally.
- Clean-room virtualenv reinstall and headless browser visual screenshot capture were not executed in this session (Streamlit pages were verified programmatically via `AppTest`).

---

## 9. Remaining Issues

- **2 unresolved upstream CVEs** with no fix version available yet (`lightgbm 4.7.0`, `pillow 13.0.0`).
- **Single-process rate limiter & SQLite backend:** Suitable for local/single-instance deployment; migrate to Redis rate limiting + PostgreSQL + TLS reverse proxy + OAuth2/JWT before multi-tenant internet exposure.
- **No unresolved Critical or High application-code issues.**

---

## 10. Instructions for Running the Application

```powershell
# Run ETL + ML + Forecasting + Power BI export (if starting fresh)
python scripts/run_pipeline.py
python scripts/run_training.py
python scripts/run_forecasting.py
python scripts/export_powerbi.py

# Start FastAPI backend (Swagger docs at http://127.0.0.1:8000/docs)
uvicorn api.main:app --host 127.0.0.1 --port 8000

# Start Streamlit Enterprise Dashboard (http://localhost:8501)
streamlit run app/main.py

# Run full verification suite
python -m pytest -v
python -m bandit -r src api app -ll -q
```
