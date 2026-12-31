# NEXCHAIN AI — Business Case Study

## Executive Context

A global retail supply chain operator (**DataCo Global**) fulfilled **65,752 unique orders (180,519 line items)** between **January 2015 and January 2018**, generating **$36.78M in gross sales**, **$33.05M in net revenue** (after **$3.73M** in discounts), and **$3.97M in net profit** (**12.00% net margin**).

However, management faces two simultaneous operational challenges:
1. **57.29% of active (non-canceled) shipments are delivered late** (54.83% across all rows including 7,754 canceled/fraud records).
2. **13,909 orders (21.15%) and 33,784 line items (18.71%) are loss-making**, accumulating **-$3.88M** in negative profit exposure.

---

## Core Analytical Discoveries

### Discovery 1 — Systematic Shipping SLA Mismatch (Primary Delivery Risk Driver)
Auditing actual vs. promised shipping durations across **172,765 active orders** reveals a structural SLA misconfiguration:
- **First Class (1-day SLA):** **100.0% of active shipments took exactly 2 days** → ~100% late rate (95.32% including canceled rows).
- **Second Class (2-day SLA):** Transit times distribute uniformly from 2–6 days → **~80% active late rate**.
- **Same Day (0-day SLA):** Driven by intraday order-hour cutoffs → **47.8% overall active late rate** (55.9% in the Jul 2017–Jan 2018 test window).
- **Standard Class (4-day SLA):** Lowest risk tier → **~39.8% active late rate**.

**SHAP Attribution (XGBoost Champion, Test ROC-AUC = 0.7859, PR-AUC = 0.8640):**
- Shipping SLA features (`shipping_mode` 43.92% + `days_for_shipment_scheduled` 27.82% + `is_priority_shipping` 7.81%) explain **79.55%** of global model importance.
- Intraday order timing (`order_hour` 7.01% + `order_hour_sin` 2.94%) captures **9.95%** — enabling tree models to beat Logistic Regression by **+0.0269 ROC-AUC** (`0.7859` vs. `0.7590`) by learning Same Day cutoff behavior.
- **SLA Ablation Proof:** Removing shipping SLA features drops test ROC-AUC to **0.5203**, proving that region, payment, and product attributes alone cannot predict delays without carrier/warehouse telemetry.

### Discovery 2 — Profit Losses Are Statistically Independent of Delays & Discounts
Many teams assume late deliveries cause financial losses. Statistical hypothesis testing disproves that assumption in this dataset:
- **Late vs. On-Time Profit (Welch t-test):** Mean `$21.62` (late) vs. `$22.58` (on-time), `t = -1.9013`, `p = 0.0573`.
- **Pearson r (Late Delivery vs. Order Profit):** `-0.00456` (`p = 0.0582`).
- **Pearson r (Discount Rate vs. Loss-Making Flag):** `+0.00378` (`p = 0.1086`).

Accordingly, NEXCHAIN AI labels all delay-penalty or margin-recovery projections explicitly as **Estimated Scenarios**, never as observed financial losses.

Top cumulative loss-exposure categories:
- **Fishing:** -$728,571 loss | 12.14% net margin | Leakage Score **77.0**
- **Camping & Hiking:** -$443,082 loss | 11.55% net margin | Leakage Score **58.2**
- **Cleats:** -$452,594 loss | 12.42% net margin | Leakage Score **58.2**
- **Cardio Equipment:** -$402,647 loss | 11.54% net margin | Leakage Score **55.2**
- **Water Sports:** -$334,570 loss | 11.62% net margin | Leakage Score **50.6**

### Discovery 3 — October 2017 Catalog Regime Shift (Forecasting Governance)
Monthly volume holds steady at ~5,100–5,300 line items/month through September 2017, then drops sharply to ~2,100 items/month in October 2017 as 19 legacy categories exit and 18 new categories enter:
- **Stable Pre-Oct 2017 Baseline (33 months):** Best model (`seasonal_naive`) achieves **WAPE 5.12% / MAPE 5.19%**.
- **Full History (incl. Oct 2017 cliff):** WAPE spikes to **114.82%** due to the structural regime change.
- **Data Governance Action:** **26 of 50 categories** (<24 months history) are explicitly excluded from extrapolation; eligible categories evaluated on continuous baseline windows achieve **3.86%–5.75% WAPE**.

---

## Quantified Decision-Support Impact (Illustrative Scenarios)

| Initiative | Basis | Estimated Effect |
|---|---|---|
| **Recalibrate First Class & Second Class SLAs** | Observed 2-day actual transit on 100% of active First Class orders | Eliminates chronic promised-vs-actual mismatch without added freight spend |
| **10% Loss-Tail Repricing / Cost Audit** | *Estimated Scenario A* (NOT guaranteed savings) | **+$388,355** potential profit uplift (12.00% → 13.18% margin) |
| **25% Loss-Tail Repricing / Cost Audit** | *Estimated Scenario B* (NOT guaranteed savings) | **+$970,887** potential profit uplift (12.00% → 14.94% margin) |
| **Pre-Dispatch Risk Triage (XGBoost)** | Real-time scoring at checkout (avg calibrated error < 1.6% by mode) | Flags Same Day afternoon cutoff & high-risk orders for proactive messaging |
