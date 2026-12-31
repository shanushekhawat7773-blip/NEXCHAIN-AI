"""Page 6: Regional Supply Chain Intelligence — Verified ISO-3 Global Mapping."""

from __future__ import annotations

import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from app.data_access import load_clean_orders
from app.theme import (
    AMBER,
    CRIMSON,
    TEAL,
    render_kpi_card,
    render_page_header,
    style_fig,
)
from src.analytics.regional import compute_regional_intelligence


@st.cache_data(ttl=600, show_spinner=False)
def _cached_regional() -> dict:
    return compute_regional_intelligence(load_clean_orders())


def render() -> None:
    render_page_header(
        "Regional Supply Chain Intelligence",
        "Global market, region, and country performance with verified ISO-3 destination mapping.",
    )

    res = _cached_regional()
    if res.get("empty"):
        st.warning("No regional data available.")
        return

    st.markdown(
        f"""
        <div class="nx-callout">
            <strong>Geographic Data Integrity Note:</strong> {res['geographic_caveat']}
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Market summary KPI cards
    mk = res["market_summary"]
    cols = st.columns(len(mk))
    for col, (_, row) in zip(cols, mk.iterrows()):
        accent = "crimson" if row["active_late_rate_pct"] >= 58 else "amber" if row["active_late_rate_pct"] >= 56 else "teal"
        with col:
            render_kpi_card(
                str(row["market"]),
                f"${row['net_revenue']/1e6:,.2f}M",
                f"Late: {row['active_late_rate_pct']:.1f}% | Margin: {row['profit_margin_pct']:.1f}%",
                accent,
            )

    st.markdown("<div style='height:10px;'></div>", unsafe_allow_html=True)

    # Global ISO-3 Choropleth Map
    metric_choice = st.radio(
        "Select Map Metric",
        ["Active Late Delivery Rate (%)", "Net Revenue ($)", "Profit Margin (%)", "Avg Delivery Time (Days)"],
        horizontal=True,
    )
    metric_map = {
        "Active Late Delivery Rate (%)": ("active_late_rate_pct", "Reds"),
        "Net Revenue ($)": ("net_revenue", "Blues"),
        "Profit Margin (%)": ("profit_margin_pct", "RdYlGn"),
        "Avg Delivery Time (Days)": ("avg_delivery_days", "Oranges"),
    }
    col_key, cscale = metric_map[metric_choice]
    c_df = res["country_summary"]
    fig_map = px.choropleth(
        c_df,
        locations="order_country_iso3",
        color=col_key,
        hover_name="order_country",
        hover_data={
            "order_items": ":,",
            "net_revenue": ":$,.0f",
            "total_profit": ":$,.0f",
            "active_late_rate_pct": ":.2f",
            "avg_delivery_days": ":.2f",
            "order_country_iso3": False,
        },
        color_continuous_scale=cscale,
        projection="natural earth",
    )
    fig_map.update_layout(margin=dict(l=0, r=0, t=30, b=0), height=430, geo=dict(showframe=False, showcoastlines=True, coastlinecolor="#CBD5E1"))
    st.plotly_chart(style_fig(fig_map, f"Global Order Destination Map — {metric_choice}", 450), use_container_width=True)

    # Regional Risk vs Margin Quadrant + Shipping Mode Mix Heatmap
    r1, r2 = st.columns(2)
    reg_df = res["region_summary"]
    thr = res["thresholds"]
    with r1:
        fig_q = px.scatter(
            reg_df,
            x="active_late_rate_pct",
            y="profit_margin_pct",
            size="net_revenue",
            color="market",
            text="order_region",
            hover_data={"order_items": ":,", "avg_delivery_days": ":.2f"},
            labels={"active_late_rate_pct": "Active Late Rate (%)", "profit_margin_pct": "Profit Margin (%)"},
        )
        fig_q.update_traces(textposition="top center", textfont=dict(size=9))
        fig_q.add_vline(x=thr["high_late_rate_p75_pct"], line_dash="dash", line_color=CRIMSON)
        fig_q.add_hline(y=thr["low_margin_p25_pct"], line_dash="dash", line_color=AMBER)
        st.plotly_chart(style_fig(fig_q, "23-Region Late Rate vs. Profit Margin Quadrant", 420), use_container_width=True)

    with r2:
        mix_df = res["shipping_mode_mix"]
        piv = mix_df.pivot(index="order_region", columns="shipping_mode", values="late_rate_pct").fillna(0)
        fig_hm = go.Figure(
            data=go.Heatmap(
                z=piv.to_numpy(),
                x=list(piv.columns),
                y=list(piv.index),
                colorscale=[[0, TEAL], [0.5, AMBER], [1, CRIMSON]],
                text=[[f"{v:.0f}%" for v in row] for row in piv.to_numpy()],
                texttemplate="%{text}",
                colorbar=dict(title="Late %", thickness=12),
            )
        )
        st.plotly_chart(style_fig(fig_hm, "Late Rate (%) Heatmap: Region × Shipping Mode", 420), use_container_width=True)

    st.markdown("### Underperforming Regions Flagged for Review")
    st.caption(
        f"Flag criteria: Active Late Rate ≥ {thr['high_late_rate_p75_pct']}% (75th percentile) "
        f"OR Profit Margin ≤ {thr['low_margin_p25_pct']}% (25th percentile)."
    )
    st.dataframe(res["underperforming_regions"].round(2), use_container_width=True, hide_index=True)
