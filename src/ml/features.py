"""Leakage-free order-placement feature definitions and transformations."""

from __future__ import annotations

import numpy as np
import pandas as pd

from src.config import LEAKAGE_COLUMNS

# Strictly available at order-placement time (no post-order fulfillment or realized profit fields)
NUMERIC_FEATURES: list[str] = [
    "days_for_shipment_scheduled",
    "unit_price",
    "quantity",
    "gross_sales",
    "discount_rate",
    "net_sales",
    "log_net_sales",
    "is_priority_shipping",
    "order_month",
    "order_quarter",
    "order_day_of_week",
    "order_hour",
    "is_weekend",
    "order_month_sin",
    "order_month_cos",
    "order_dow_sin",
    "order_dow_cos",
    "order_hour_sin",
    "order_hour_cos",
]

CATEGORICAL_FEATURES: list[str] = [
    "shipping_mode",
    "market",
    "order_region",
    "customer_segment",
    "payment_type",
    "department_name",
    "category_name",
    "customer_country",
    "customer_state_clean",
]

ALL_MODEL_FEATURES: list[str] = NUMERIC_FEATURES + CATEGORICAL_FEATURES

# Features that directly encode shipping SLA promise (used for ablation test)
SLA_FEATURES: list[str] = [
    "shipping_mode",
    "days_for_shipment_scheduled",
    "is_priority_shipping",
]

# Post-order outcome & realized financial columns strictly excluded from ML features
EXCLUDED_FEATURES_DOCUMENTED: dict[str, str] = {
    "days_for_shipping_real": "Post-shipment outcome — causes 100% deterministic leakage with scheduled days",
    "shipping_date": "Post-order timestamp — subtracting order_date leaks actual transit time",
    "delivery_status": "Direct label encoding of target ('Late delivery' <=> Late_delivery_risk=1)",
    "order_status": "Post-order lifecycle state (CANCELED/SUSPECTED_FRAUD/COMPLETE)",
    "shipping_delay_days": "Derived from real - scheduled shipping days",
    "late_delivery_risk": "Target variable itself",
    "order_profit": "Excluded from early placement model to avoid post-fulfillment cost leakage",
    "profit_ratio": "Derived from realized order profit",
    "computed_profit_margin": "Derived from realized order profit",
    "implied_cost": "Derived from realized order profit",
}


def engineer_order_features(df: pd.DataFrame) -> pd.DataFrame:
    """Create strictly order-placement-time features from a dataframe.

    Works for both full cleaned datasets and single-row API prediction payloads.
    """
    out = df.copy()

    # Ensure no accidental leakage columns are needed
    if "order_date" in out.columns:
        od = pd.to_datetime(out["order_date"])
        out["order_month"] = od.dt.month.astype(int)
        out["order_quarter"] = od.dt.quarter.astype(int)
        out["order_day_of_week"] = od.dt.day_of_week.astype(int)
        out["order_hour"] = od.dt.hour.astype(int)
        out["is_weekend"] = (out["order_day_of_week"] >= 5).astype(int)

    # Numeric fallbacks & engineered features
    out["unit_price"] = pd.to_numeric(out["unit_price"], errors="coerce").fillna(0.0)
    out["quantity"] = pd.to_numeric(out["quantity"], errors="coerce").fillna(1.0)
    out["discount_rate"] = pd.to_numeric(out["discount_rate"], errors="coerce").fillna(0.0).clip(0.0, 0.99)
    if "gross_sales" not in out.columns:
        out["gross_sales"] = out["unit_price"] * out["quantity"]
    if "net_sales" not in out.columns:
        out["net_sales"] = out["gross_sales"] * (1.0 - out["discount_rate"])

    out["log_net_sales"] = np.log1p(np.maximum(out["net_sales"].astype(float), 0.0))

    mode_str = out["shipping_mode"].astype(str).str.strip()
    sched_map = {"Same Day": 0, "First Class": 1, "Second Class": 2, "Standard Class": 4}
    if "days_for_shipment_scheduled" not in out.columns:
        out["days_for_shipment_scheduled"] = mode_str.map(sched_map).fillna(4).astype(int)
    else:
        out["days_for_shipment_scheduled"] = pd.to_numeric(
            out["days_for_shipment_scheduled"], errors="coerce"
        ).fillna(mode_str.map(sched_map)).fillna(4).astype(int)

    out["is_priority_shipping"] = mode_str.isin(["Same Day", "First Class", "Second Class"]).astype(int)

    # Cyclical time encodings
    out["order_month_sin"] = np.sin(2.0 * np.pi * out["order_month"] / 12.0)
    out["order_month_cos"] = np.cos(2.0 * np.pi * out["order_month"] / 12.0)
    out["order_dow_sin"] = np.sin(2.0 * np.pi * out["order_day_of_week"] / 7.0)
    out["order_dow_cos"] = np.cos(2.0 * np.pi * out["order_day_of_week"] / 7.0)
    out["order_hour_sin"] = np.sin(2.0 * np.pi * out["order_hour"] / 24.0)
    out["order_hour_cos"] = np.cos(2.0 * np.pi * out["order_hour"] / 24.0)

    # Clean categoricals as strings
    for col in CATEGORICAL_FEATURES:
        if col not in out.columns:
            out[col] = "Unknown"
        else:
            out[col] = out[col].fillna("Unknown").astype(str).str.strip()

    # Double-check zero leakage columns enter feature frame
    selected = out[ALL_MODEL_FEATURES].copy()
    leaked = set(selected.columns) & set(LEAKAGE_COLUMNS)
    if leaked:
        raise RuntimeError(f"Leakage columns detected in feature matrix: {leaked}")
    return selected


def filter_ml_cohort(df: pd.DataFrame) -> pd.DataFrame:
    """Return active (non-canceled, non-fraud) order items for delivery-risk modeling."""
    if "is_canceled_or_fraud" in df.columns:
        return df[df["is_canceled_or_fraud"] == 0].copy()
    if "order_status" in df.columns:
        return df[~df["order_status"].isin(["CANCELED", "SUSPECTED_FRAUD"])].copy()
    return df.copy()
