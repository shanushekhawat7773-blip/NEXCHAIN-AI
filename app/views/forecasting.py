"""Page 5: Demand Forecasting Engine — Time-Series Models & Uncertainty Bands."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from app.data_access import load_json_artifact
from app.theme import (
    NAVY,
    PRIMARY,
    TEAL,
    render_kpi_card,
    render_page_header,
    style_fig,
)


def _plot_forecast_series(series_data: dict, title: str, height: int = 380) -> go.Figure:
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=series_data["historical_dates"],
            y=series_data["historical_demand"],
            name="Historical Demand (Units)",
            mode="lines+markers",
            line=dict(color=NAVY, width=2.2),
        )
    )
    # 80% prediction interval ribbon
    fc_x = series_data["forecast_dates"]
    fig.add_trace(
        go.Scatter(
            x=fc_x + fc_x[::-1],
            y=series_data["forecast_upper_80"] + series_data["forecast_lower_80"][::-1],
            fill="toself",
            fillcolor="rgba(29, 78, 216, 0.14)",
            line=dict(color="rgba(255,255,255,0)"),
            hoverinfo="skip",
            name="80% Prediction Interval",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=fc_x,
            y=series_data["forecast_demand"],
            name=f"Forecast ({series_data['best_model']})",
            mode="lines+markers",
            line=dict(color=PRIMARY, width=2.6, dash="dash"),
        )
    )
    fig.update_layout(yaxis_title="Monthly Units Demanded", xaxis_title="Month")
    return style_fig(fig, title, height)


def render() -> None:
    render_page_header(
        "Demand Forecasting Engine",
        "Time-based validated monthly unit demand forecasting (Seasonal Naive, Moving Average, Holt-Winters ETS, SARIMA).",
    )

    fc = load_json_artifact("forecast_artifacts.json")
    if not fc:
        st.error("Forecast artifacts missing. Run `python scripts/run_forecasting.py` first.")
        return

    gf = fc["global_full_history"]
    gs = fc["global_stable_regime"]
    best_s = next((r for r in gs["leaderboard"] if r["model"] == gs["best_model"]), {})
    best_f = next((r for r in gf["leaderboard"] if r["model"] == gf["best_model"]), {})

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        render_kpi_card("Stable Regime WAPE", f"{best_s.get('wape_pct', 0):.2f}%", f"Jan 2015–Sep 2017 | {gs['best_model']}", "teal")
    with k2:
        render_kpi_card("Full History WAPE", f"{best_f.get('wape_pct', 0):.2f}%", "Impacted by Oct 2017 shift", "amber")
    with k3:
        render_kpi_card("Eligible Categories", f"{fc['eligible_category_count']}", "≥24 months history", "navy")
    with k4:
        render_kpi_card("Excluded Categories", f"{fc['excluded_category_count']}", "<24 months (not extrapolated)", "crimson")

    st.markdown(
        f"""
        <div class="nx-callout warn">
            <strong>Critical Regime Shift & Scope Notice:</strong>
            {gf['regime_shift_note']}<br/>
            <em>{fc['distinction_note']}</em>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Global View Tabs
    tab_stable, tab_full = st.tabs(["Stable Pre-Oct 2017 Regime (Baseline Accuracy)", "Full History (incl. Oct 2017 Shift)"])
    with tab_stable:
        st.plotly_chart(_plot_forecast_series(gs, "All Categories — Baseline Stable Regime Forecast (Jan 2015–Sep 2017)"), use_container_width=True)
        st.dataframe(pd.DataFrame(gs["leaderboard"]), use_container_width=True, hide_index=True)
    with tab_full:
        st.plotly_chart(_plot_forecast_series(gf, "All Categories — Full History Forecast (Shows Oct 2017 Drop)"), use_container_width=True)
        st.dataframe(pd.DataFrame(gf["leaderboard"]), use_container_width=True, hide_index=True)

    # Interactive Category-Level Forecasting
    st.markdown("### Category-Level Demand Forecast & Planning Signals")
    cat_summary = pd.DataFrame(fc["category_summary"])
    selected_cat = st.selectbox("Select Eligible Product Category (≥24 months history)", list(fc["category_forecasts"].keys()))
    c_data = fc["category_forecasts"][selected_cat]

    c1, c2 = st.columns([1.6, 1])
    with c1:
        st.plotly_chart(_plot_forecast_series(c_data, f"{selected_cat} — Monthly Unit Demand & 6-Month Forecast", 360), use_container_width=True)
        st.caption(c_data.get("regime_shift_note", ""))
    with c2:
        st.markdown(f"**Selected Best Model:** `{c_data['best_model']}`")
        st.markdown(f"**Planning Signal:** {c_data['planning_flag']}")
        st.markdown(f"**Recent 6M Avg:** {c_data['recent_6m_avg']:.1f} units/mo | **Zero-Demand Months:** {c_data['zero_demand_months']}")
        st.dataframe(pd.DataFrame(c_data["leaderboard"]), use_container_width=True, hide_index=True)

        # Monthly seasonality profile
        s_df = pd.DataFrame(c_data["seasonality_index"])
        fig_s = go.Figure(
            go.Bar(
                x=s_df["month"],
                y=s_df["index"],
                marker_color=[TEAL if v >= 1.0 else "#94A3B8" for v in s_df["index"]],
            )
        )
        fig_s.add_hline(y=1.0, line_dash="dash", line_color=NAVY)
        fig_s.update_layout(xaxis=dict(title="Calendar Month", dtick=1), yaxis=dict(title="Index (1.0 = Avg)"))
        st.plotly_chart(style_fig(fig_s, f"Seasonality Index — {selected_cat}", 220), use_container_width=True)

    st.markdown("### All Modeled Categories Summary")
    st.dataframe(cat_summary, use_container_width=True, hide_index=True)

    with st.expander(f"Excluded Short-History Categories ({fc['excluded_category_count']} categories < 24 months)"):
        st.caption("These categories are intentionally NOT forecasted to prevent fabricated or unreliable extrapolation.")
        st.dataframe(pd.DataFrame(fc["excluded_short_history_categories"]), use_container_width=True, hide_index=True)
