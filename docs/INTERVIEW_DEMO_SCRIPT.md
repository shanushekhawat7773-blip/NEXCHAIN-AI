# NEXCHAIN AI — Internship Interview Demo Script (5 Minutes)

## Minute 0:00–0:45 — Hook & Business Framing
> "Most DataCo portfolios build a chart dashboard and accidentally train a 99%-accurate model by leaking actual shipping dates. I built **NEXCHAIN AI** as an enterprise-grade, leakage-free decision-support platform on all **180,519 line items** and **65,752 orders**—combining SQL star-schema analytics, chronological ML, SHAP explainability, time-series forecasting, a FastAPI backend, Power BI exports, and a grounded AI Copilot."

## Minute 0:45–1:45 — Data Engineering & SQL Rigor (`Executive Intelligence`)
- Point out real anomalies discovered in EDA:
  - `Product Description` 100% null, masked email/password constants, duplicate columns (`Benefit per order == Order Profit Per Order`).
  - `Customer State` containing zip codes (`95758`, `91732`), Spanish `Order Country` names mapped to ISO-3 codes (no invented coordinates!).
  - **`CANCELED`/`SUSPECTED_FRAUD` (7,754 rows) labeled `Late_delivery_risk = 0`** → why we track **Active Late Rate (57.29%)** separately from All-Rows Rate (54.83%).
- Show dynamic cross-filters and mention all 6 normalized SQL tables + 9 analytical views.

## Minute 1:45–3:00 — Leakage-Free ML & Live Scoring (`AI Delivery Risk` + `SHAP`)
- Walk through the chronological split (Train 2015–2016, Val H1 2017, Test Jul 2017–Jan 2018).
- Highlight the **XGBoost champion (ROC-AUC 0.7859, PR-AUC 0.8640, Brier 0.1724)** beating Logistic Regression (0.7590) by **+0.0269 ROC-AUC** because tree models learn the intraday `order_hour` cutoff for Same Day orders (predicted 55.84% vs actual 55.88%!).
- Run a **live prediction** switching `First Class` vs `Standard Class` to show SHAP waterfall attributions shifting in real time.
- Drop the **SLA Ablation Bomb**: removing SLA features drops ROC-AUC to **0.5203** — proving operational telemetry (carrier scans, warehouse origin, weight) is the real next-phase data investment.

## Minute 3:00–4:00 — Statistical Honesty (`Profit Leakage` + `Demand Forecasting`)
- On **Profit Leakage**: show Welch's t-test (`p = 0.0573`) and Pearson `r = -0.00456` proving delays don't directly cause negative profit in this dataset—explaining why scenarios are labeled *Estimated*.
- On **Demand Forecasting**: toggle between **Stable Pre-Oct 2017 (WAPE 5.12%)** and **Full History (WAPE 114.82%)**, demonstrating how catching the Oct 2017 assortment shift prevented garbage forecasts and caused us to exclude 26 short-history categories.

## Minute 4:00–5:00 — Architecture, Copilot & Tests
- Ask the **AI Supply Chain Copilot**: *"Which shipping mode performs best?"* — point out zero arbitrary SQL execution, cited SQL views, and no API key required.
- Mention the **FastAPI REST API** (`/docs`), **Power BI star-schema exports**, **Dockerfile / docker-compose**, and **verified pytest suite**.
