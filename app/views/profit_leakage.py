"""Page 4: Profit Leakage Intelligence — Financial Diagnostics, Stats Tests & Scenarios."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from app.data_access import load_clean_orders
from app.theme import (
    AMBER,
    CRIMSON,
    NAVY,
    PRIMARY,
    TEAL,
    render_kpi_card,
    render_page_header,
    style_fig,
)
from src.analytics.profitability import compute_profitability_analysis


@st.cache_data(ttl=600, show_spinner=False)
def _cached_profitability() -> dict:
    return compute_profitability_analysis(load_clean_orders())


def render() -> None:
    render_page_header(
        "Profit Leakage Intelligence",
        "Order-level and SKU-level P&L analysis, transparent leakage scoring, statistical causality checks, and improvement scenarios.",
    )

    res = _cached_profitability()
    if res.get("empty"):
        st.warning("No data available.")
        return

    s = res["summary"]
    k1, k2, k3, k4, k5 = st.columns(5)
    with k1:
        render_kpi_card("Total Identified Loss", f"${s['total_loss_amount']/1e6:,.2f}M", "Sum of negative-profit items", "crimson")
    with k2:
        render_kpi_card("Loss-Making Orders", f"{s['loss_making_orders']:,}", f"{s['loss_making_orders_pct']:.1f}% of {s['total_orders']:,} orders", "crimson")
    with k3:
        render_kpi_card("Loss-Making Items", f"{s['loss_making_items']:,}", f"{s['loss_making_items_pct']:.2f}% of line items", "amber")
    with k4:
        render_kpi_card("Low-Margin Items (0–5%)", f"{s['low_margin_items']:,}", "Thin contribution margin", "amber")
    with k5:
        render_kpi_card("Net Profit Margin", f"{s['profit_margin_net_pct']:.2f}%", f"Total profit: ${s['total_profit']/1e6:,.2f}M", "teal")

    # Statistical Hypothesis Test Banner (HONEST causality check!)
    st_res = res["statistical_tests"]
    if "pearson_r_late_vs_profit" in st_res:
        st.markdown(
            f"""
            <div class="nx-callout warn">
                <strong>Statistical Causality Check (Observed Data — Not Assumed):</strong>
                Pearson r (Late Delivery vs. Order Profit) = <strong>{st_res['pearson_r_late_vs_profit']:.5f}</strong> (p = {st_res['pearson_p_late_vs_profit']:.4f}) |
                Welch t-test mean profit Late (<strong>${st_res['mean_profit_late']:.2f}</strong>) vs. On-Time (<strong>${st_res['mean_profit_ontime']:.2f}</strong>), p = {st_res['late_vs_ontime_profit_p_value']:.4f} |
                Pearson r (Discount Rate vs. Loss Flag) = <strong>{st_res['pearson_r_discount_vs_loss_flag']:.5f}</strong>.<br/>
                {st_res['finding']}
            </div>
            """,
            unsafe_allow_html=True,
        )

    # Row 1: Category Leakage Ranking + High-Sales vs Low-Margin Product Scatter
    cat_df = res["category_profitability"]
    prod_df = res["product_profitability"]
    c1, c2 = st.columns(2)
    with c1:
        top_leak = cat_df.head(12).sort_values("leakage_score", ascending=True)
        fig_leak = go.Figure(
            go.Bar(
                y=top_leak["category_name"],
                x=top_leak["leakage_score"],
                orientation="h",
                marker_color=[CRIMSON if v >= 60 else AMBER if v >= 35 else PRIMARY for v in top_leak["leakage_score"]],
                text=[f"{v:.1f} (${loss_amt/1e3:,.0f}k)" for v, loss_amt in zip(top_leak["leakage_score"], top_leak["total_loss"])],
                textposition="outside",
            )
        )
        fig_leak.update_layout(xaxis=dict(title="Leakage Score (0–100)", range=[0, 125]), hovermode="y")
        st.plotly_chart(style_fig(fig_leak, "Top 12 Categories by Profit Leakage Score", 400), use_container_width=True)
        st.caption(res["leakage_score_formula"])

    with c2:
        fig_scat = px.scatter(
            prod_df.head(80),
            x="net_revenue",
            y="profit_margin_pct",
            size="items",
            color="total_loss",
            color_continuous_scale=[[0, CRIMSON], [0.5, AMBER], [1, TEAL]],
            hover_name="product_name",
            hover_data={"category_name": True, "total_profit": ":,.0f", "avg_discount_pct": ":.1f"},
            labels={"net_revenue": "Net Revenue ($)", "profit_margin_pct": "Profit Margin (%)", "total_loss": "Loss ($)"},
        )
        fig_scat.add_hline(y=0, line_dash="dash", line_color=CRIMSON)
        st.plotly_chart(style_fig(fig_scat, "High-Sales vs. Profit Margin Matrix (Products)", 400), use_container_width=True)

    # Row 2: Discount Impact + Shipping Mode Profitability
    d1, d2 = st.columns(2)
    with d1:
        disc_df = res["discount_impact"]
        fig_disc = go.Figure()
        fig_disc.add_bar(x=disc_df["discount_band"].astype(str), y=disc_df["loss_rate_pct"], name="Loss-Item Rate (%)", marker_color=CRIMSON, opacity=0.8)
        fig_disc.add_trace(go.Scatter(x=disc_df["discount_band"].astype(str), y=disc_df["profit_margin_pct"], name="Profit Margin (%)", yaxis="y2", mode="lines+markers", line=dict(color=TEAL, width=2.5)))
        fig_disc.update_layout(yaxis=dict(title="Loss-Item Rate (%)", range=[0, 35]), yaxis2=dict(title="Profit Margin (%)", overlaying="y", side="right", showgrid=False))
        st.plotly_chart(style_fig(fig_disc, "Discount Band Impact on Loss Rate & Margin", 340), use_container_width=True)

    with d2:
        mode_df = res["shipping_mode_profitability"]
        fig_mp = go.Figure()
        fig_mp.add_bar(x=mode_df["shipping_mode"], y=mode_df["total_profit"], name="Net Profit ($)", marker_color=NAVY)
        fig_mp.add_trace(go.Scatter(x=mode_df["shipping_mode"], y=mode_df["profit_margin_pct"], name="Margin (%)", yaxis="y2", mode="lines+markers", line=dict(color=AMBER, width=2.5)))
        fig_mp.update_layout(yaxis=dict(title="Net Profit ($)"), yaxis2=dict(title="Margin (%)", overlaying="y", side="right", showgrid=False, range=[0, 20]))
        st.plotly_chart(style_fig(fig_mp, "Profitability by Shipping Mode", 340), use_container_width=True)

    # Estimated Operational Scenarios
    st.markdown("### Estimated Operational Improvement Scenarios")
    st.caption("All scenario figures below are illustrative estimates — NOT guaranteed savings or observed delay penalties.")
    scen_df = pd.DataFrame(res["scenarios"])
    st.dataframe(scen_df, use_container_width=True, hide_index=True)

    with st.expander("Top 25 Most Severe Loss-Making Orders (Order-Level P&L)"):
        tlo = res["top_loss_orders"].copy()
        tlo["net_revenue"] = tlo["net_revenue"].round(2)
        tlo["order_profit"] = tlo["order_profit"].round(2)
        tlo["profit_margin_pct"] = tlo["profit_margin_pct"].round(2)
        st.dataframe(tlo, use_container_width=True, hide_index=True)
