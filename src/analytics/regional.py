"""Regional Supply Chain Intelligence using real geographic mappings (no invented coords)."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd


def compute_regional_intelligence(df: pd.DataFrame) -> dict[str, Any]:
    """Compute market, region, and ISO-3 country supply chain metrics."""
    if df.empty:
        return {"empty": True}

    active = df[df["is_canceled_or_fraud"] == 0]

    # Market summary
    market_df = (
        df.groupby("market", as_index=False)
        .agg(
            unique_orders=("order_id", "nunique"),
            order_items=("order_item_id", "count"),
            net_revenue=("net_sales", "sum"),
            total_profit=("order_profit", "sum"),
            late_rate_all_pct=("late_delivery_risk", lambda s: float(s.mean() * 100.0)),
            avg_delivery_days=("days_for_shipping_real", "mean"),
        )
    )
    market_active = (
        active.groupby("market", as_index=False)
        .agg(active_late_rate_pct=("late_delivery_risk", lambda s: float(s.mean() * 100.0)))
    )
    market_df = market_df.merge(market_active, on="market", how="left")
    market_df["profit_margin_pct"] = np.where(
        market_df["net_revenue"] > 0, market_df["total_profit"] / market_df["net_revenue"] * 100.0, 0.0
    )
    market_df = market_df.sort_values("net_revenue", ascending=False).reset_index(drop=True)

    # Region summary (23 regions)
    region_df = (
        df.groupby(["market", "order_region"], as_index=False)
        .agg(
            unique_orders=("order_id", "nunique"),
            order_items=("order_item_id", "count"),
            net_revenue=("net_sales", "sum"),
            total_profit=("order_profit", "sum"),
            avg_delivery_days=("days_for_shipping_real", "mean"),
            avg_scheduled_days=("days_for_shipment_scheduled", "mean"),
            avg_delay_days=("shipping_delay_days", "mean"),
            loss_items=("is_loss_making", "sum"),
        )
    )
    reg_active = (
        active.groupby("order_region", as_index=False)
        .agg(active_late_rate_pct=("late_delivery_risk", lambda s: float(s.mean() * 100.0)))
    )
    region_df = region_df.merge(reg_active, on="order_region", how="left")
    region_df["profit_margin_pct"] = np.where(
        region_df["net_revenue"] > 0, region_df["total_profit"] / region_df["net_revenue"] * 100.0, 0.0
    )
    region_df = region_df.sort_values("active_late_rate_pct", ascending=False).reset_index(drop=True)

    # Country choropleth (ISO-3 verified mapping, Spanish -> English)
    country_df = (
        df.dropna(subset=["order_country_iso3"])
        .groupby(["order_country", "order_country_iso3", "market"], as_index=False)
        .agg(
            unique_orders=("order_id", "nunique"),
            order_items=("order_item_id", "count"),
            net_revenue=("net_sales", "sum"),
            total_profit=("order_profit", "sum"),
            avg_delivery_days=("days_for_shipping_real", "mean"),
        )
    )
    c_active = (
        active.dropna(subset=["order_country_iso3"])
        .groupby("order_country_iso3", as_index=False)
        .agg(active_late_rate_pct=("late_delivery_risk", lambda s: float(s.mean() * 100.0)))
    )
    country_df = country_df.merge(c_active, on="order_country_iso3", how="left")
    country_df["profit_margin_pct"] = np.where(
        country_df["net_revenue"] > 0, country_df["total_profit"] / country_df["net_revenue"] * 100.0, 0.0
    )
    country_df = country_df.sort_values("net_revenue", ascending=False).reset_index(drop=True)

    # Shipping mode mix by region
    mode_mix = (
        df.groupby(["order_region", "shipping_mode"], as_index=False)
        .agg(
            items=("order_item_id", "count"),
            late_rate_pct=("late_delivery_risk", lambda s: float(s.mean() * 100.0)),
        )
    )

    # Underperforming region flags (above 75th percentile active late rate OR below 25th pct margin)
    p75_late = float(region_df["active_late_rate_pct"].quantile(0.75))
    p25_margin = float(region_df["profit_margin_pct"].quantile(0.25))
    underperforming = region_df[
        (region_df["active_late_rate_pct"] >= p75_late) | (region_df["profit_margin_pct"] <= p25_margin)
    ].copy()

    return {
        "empty": False,
        "market_summary": market_df,
        "region_summary": region_df,
        "country_summary": country_df,
        "shipping_mode_mix": mode_mix,
        "underperforming_regions": underperforming,
        "thresholds": {
            "high_late_rate_p75_pct": round(p75_late, 2),
            "low_margin_p25_pct": round(p25_margin, 2),
        },
        "geographic_caveat": (
            "Raw Latitude/Longitude columns in DataCo represent CUSTOMER billing addresses "
            "(primarily USA & Puerto Rico), NOT destination Order Cities. Therefore, destination "
            "maps use verified ISO-3 country codes derived from normalized Spanish Order Country names "
            "rather than inventing destination coordinates."
        ),
    }
