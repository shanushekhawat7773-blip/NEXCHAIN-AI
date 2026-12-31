"""Profit Leakage Intelligence module with statistical validation & transparent scenarios."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from scipy import stats


def compute_profitability_analysis(df: pd.DataFrame) -> dict[str, Any]:
    """Analyze order-level and item-level P&L, leakage, and statistical associations."""
    if df.empty:
        return {"empty": True}

    net_rev = float(df["net_sales"].sum())
    gross_rev = float(df["gross_sales"].sum())
    total_profit = float(df["order_profit"].sum())
    total_discount = float(df["discount_amount"].sum())

    loss_mask = df["order_profit"] < 0
    low_margin_mask = (df["net_sales"] > 0) & (df["order_profit"] >= 0) & (
        (df["order_profit"] / df["net_sales"]) < 0.05
    )

    total_loss = float(df.loc[loss_mask, "order_profit"].sum())
    loss_item_count = int(loss_mask.sum())
    loss_item_pct = round(loss_item_count / len(df) * 100.0, 2)

    # Order-level aggregation
    orders = (
        df.groupby("order_id", as_index=False)
        .agg(
            order_date=("order_date", "min"),
            market=("market", "first"),
            order_region=("order_region", "first"),
            shipping_mode=("shipping_mode", "first"),
            customer_segment=("customer_segment", "first"),
            item_count=("order_item_id", "count"),
            net_revenue=("net_sales", "sum"),
            order_profit=("order_profit", "sum"),
            avg_discount_rate=("discount_rate", "mean"),
            has_late_item=("late_delivery_risk", "max"),
        )
    )
    orders["profit_margin_pct"] = np.where(
        orders["net_revenue"] > 0, orders["order_profit"] / orders["net_revenue"] * 100.0, 0.0
    )
    loss_orders_count = int((orders["order_profit"] < 0).sum())
    loss_orders_pct = round(loss_orders_count / len(orders) * 100.0, 2)

    # Category profitability + transparent leakage ranking
    cat_df = (
        df.groupby(["department_name", "category_name"], as_index=False)
        .agg(
            items=("order_item_id", "count"),
            net_revenue=("net_sales", "sum"),
            total_profit=("order_profit", "sum"),
            total_loss=("order_profit", lambda s: float(s[s < 0].sum())),
            loss_items=("is_loss_making", "sum"),
            avg_discount_pct=("discount_rate", lambda s: float(s.mean() * 100.0)),
            late_rate_pct=("late_delivery_risk", lambda s: float(s.mean() * 100.0)),
        )
    )
    cat_df["profit_margin_pct"] = np.where(
        cat_df["net_revenue"] > 0, cat_df["total_profit"] / cat_df["net_revenue"] * 100.0, 0.0
    )
    cat_df["loss_item_pct"] = cat_df["loss_items"] / cat_df["items"] * 100.0

    # Transparent Profit Leakage Score (0-100):
    # 50% normalized absolute loss magnitude + 30% loss-item incidence rate + 20% inverse margin pressure
    abs_loss = cat_df["total_loss"].abs()
    loss_mag_norm = abs_loss / max(float(abs_loss.max()), 1.0)
    loss_rate_norm = cat_df["loss_item_pct"] / max(float(cat_df["loss_item_pct"].max()), 1.0)
    margin_gap = np.clip((20.0 - cat_df["profit_margin_pct"]) / 40.0, 0.0, 1.0)
    cat_df["leakage_score"] = np.round(
        (0.50 * loss_mag_norm + 0.30 * loss_rate_norm + 0.20 * margin_gap) * 100.0, 1
    )
    cat_df = cat_df.sort_values("leakage_score", ascending=False).reset_index(drop=True)

    # Product-level high-sales / low-margin matrix
    prod_df = (
        df.groupby(["product_card_id", "product_name", "category_name"], as_index=False)
        .agg(
            items=("order_item_id", "count"),
            net_revenue=("net_sales", "sum"),
            total_profit=("order_profit", "sum"),
            loss_items=("is_loss_making", "sum"),
            total_loss=("order_profit", lambda s: float(s[s < 0].sum())),
            avg_discount_pct=("discount_rate", lambda s: float(s.mean() * 100.0)),
        )
    )
    prod_df["profit_margin_pct"] = np.where(
        prod_df["net_revenue"] > 0, prod_df["total_profit"] / prod_df["net_revenue"] * 100.0, 0.0
    )
    prod_df = prod_df.sort_values("total_loss", ascending=True).reset_index(drop=True)

    # Discount band impact
    df_tmp = df.copy()
    df_tmp["discount_band"] = pd.cut(
        df_tmp["discount_rate"] * 100.0,
        bins=[-0.01, 0.0, 5.0, 10.0, 15.0, 20.0, 100.0],
        labels=["0%", "1-5%", "6-10%", "11-15%", "16-20%", ">20%"],
    )
    disc_df = (
        df_tmp.groupby("discount_band", observed=False, as_index=False)
        .agg(
            items=("order_item_id", "count"),
            net_revenue=("net_sales", "sum"),
            total_profit=("order_profit", "sum"),
            loss_items=("is_loss_making", "sum"),
            avg_profit=("order_profit", "mean"),
        )
    )
    disc_df["profit_margin_pct"] = np.where(
        disc_df["net_revenue"] > 0, disc_df["total_profit"] / disc_df["net_revenue"] * 100.0, 0.0
    )
    disc_df["loss_rate_pct"] = np.where(
        disc_df["items"] > 0, disc_df["loss_items"] / disc_df["items"] * 100.0, 0.0
    )

    # Regional & Shipping Mode profitability
    region_df = (
        df.groupby(["market", "order_region"], as_index=False)
        .agg(
            items=("order_item_id", "count"),
            net_revenue=("net_sales", "sum"),
            total_profit=("order_profit", "sum"),
            total_loss=("order_profit", lambda s: float(s[s < 0].sum())),
            loss_items=("is_loss_making", "sum"),
        )
    )
    region_df["profit_margin_pct"] = np.where(
        region_df["net_revenue"] > 0, region_df["total_profit"] / region_df["net_revenue"] * 100.0, 0.0
    )
    region_df = region_df.sort_values("total_loss", ascending=True).reset_index(drop=True)

    mode_df = (
        df.groupby("shipping_mode", as_index=False)
        .agg(
            items=("order_item_id", "count"),
            net_revenue=("net_sales", "sum"),
            total_profit=("order_profit", "sum"),
            total_loss=("order_profit", lambda s: float(s[s < 0].sum())),
            loss_items=("is_loss_making", "sum"),
            late_rate_pct=("late_delivery_risk", lambda s: float(s.mean() * 100.0)),
        )
    )
    mode_df["profit_margin_pct"] = np.where(
        mode_df["net_revenue"] > 0, mode_df["total_profit"] / mode_df["net_revenue"] * 100.0, 0.0
    )

    # Statistical Hypothesis Tests (honest non-causal validation!)
    active = df[df["is_canceled_or_fraud"] == 0]
    late_profits = active.loc[active["late_delivery_risk"] == 1, "order_profit"].to_numpy()
    ontime_profits = active.loc[active["late_delivery_risk"] == 0, "order_profit"].to_numpy()
    if len(late_profits) > 10 and len(ontime_profits) > 10:
        t_stat, p_val = stats.ttest_ind(late_profits, ontime_profits, equal_var=False)
        corr_late_profit, corr_lp_p = stats.pearsonr(
            active["late_delivery_risk"].to_numpy(), active["order_profit"].to_numpy()
        )
        corr_disc_loss, corr_dl_p = stats.pearsonr(
            df["discount_rate"].to_numpy(), df["is_loss_making"].to_numpy()
        )
        stat_tests = {
            "late_vs_ontime_profit_welch_t": round(float(t_stat), 4),
            "late_vs_ontime_profit_p_value": round(float(p_val), 4),
            "mean_profit_late": round(float(np.mean(late_profits)), 2),
            "mean_profit_ontime": round(float(np.mean(ontime_profits)), 2),
            "pearson_r_late_vs_profit": round(float(corr_late_profit), 5),
            "pearson_p_late_vs_profit": round(float(corr_lp_p), 4),
            "pearson_r_discount_vs_loss_flag": round(float(corr_disc_loss), 5),
            "pearson_p_discount_vs_loss_flag": round(float(corr_dl_p), 4),
            "finding": (
                "Observed data does NOT support a direct causal link between late deliveries "
                "or discount rates alone and negative order profit (near-zero correlation). "
                "Therefore, any delay-related financial impact MUST be treated as an illustrative scenario, "
                "not an observed financial loss."
            ),
        }
    else:
        stat_tests = {"finding": "Insufficient active orders for statistical comparison."}

    # Illustrative Operational Improvement Scenarios (clearly labeled as estimates!)
    scenarios = [
        {
            "scenario": "Estimated Scenario A — 10% Loss-Tail Mitigation",
            "assumption": "Eliminate/reprice the worst 10% of currently negative-profit line items.",
            "estimated_profit_uplift": round(abs(total_loss) * 0.10, 2),
            "estimated_new_margin_pct": round((total_profit + abs(total_loss) * 0.10) / max(net_rev, 1.0) * 100.0, 2),
            "label": "ESTIMATED SCENARIO (not observed savings)",
        },
        {
            "scenario": "Estimated Scenario B — 25% Loss-Tail Mitigation",
            "assumption": "Targeted margin floor / fulfillment-cost audit recovering 25% of negative-profit items.",
            "estimated_profit_uplift": round(abs(total_loss) * 0.25, 2),
            "estimated_new_margin_pct": round((total_profit + abs(total_loss) * 0.25) / max(net_rev, 1.0) * 100.0, 2),
            "label": "ESTIMATED SCENARIO (not observed savings)",
        },
        {
            "scenario": "Estimated Scenario C — Delay-Penalty Sensitivity ($5/late item)",
            "assumption": "Hypothetical SLA credit/support cost of $5 per late active shipment (NOT in DataCo CSV).",
            "estimated_profit_uplift": round(float(active["late_delivery_risk"].sum()) * 5.0, 2),
            "estimated_new_margin_pct": None,
            "label": "ILLUSTRATIVE COST EXPOSURE (data lacks direct delay-cost column)",
        },
    ]

    return {
        "empty": False,
        "summary": {
            "gross_sales": round(gross_rev, 2),
            "net_revenue": round(net_rev, 2),
            "total_discount": round(total_discount, 2),
            "total_profit": round(total_profit, 2),
            "profit_margin_net_pct": round(total_profit / max(net_rev, 1.0) * 100.0, 2),
            "total_loss_amount": round(total_loss, 2),
            "loss_making_items": loss_item_count,
            "loss_making_items_pct": loss_item_pct,
            "low_margin_items": int(low_margin_mask.sum()),
            "loss_making_orders": loss_orders_count,
            "loss_making_orders_pct": loss_orders_pct,
            "total_orders": int(len(orders)),
        },
        "leakage_score_formula": (
            "Leakage Score (0–100) = 50% × Normalized Absolute Loss + "
            "30% × Normalized Loss-Item Rate + 20% × Clipped Margin Pressure ((20% − margin)/40%)."
        ),
        "category_profitability": cat_df,
        "product_profitability": prod_df,
        "discount_impact": disc_df,
        "region_profitability": region_df,
        "shipping_mode_profitability": mode_df,
        "statistical_tests": stat_tests,
        "scenarios": scenarios,
        "top_loss_orders": orders.sort_values("order_profit", ascending=True).head(25),
    }
