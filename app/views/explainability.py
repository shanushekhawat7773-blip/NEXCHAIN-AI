"""Page 3: Explainable AI (SHAP) — Global Drivers & Distribution Insights."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from app.data_access import load_json_artifact
from app.theme import (
    CRIMSON,
    NAVY,
    PRIMARY,
    TEAL,
    render_kpi_card,
    render_page_header,
    style_fig,
)


def render() -> None:
    render_page_header(
        "Explainable AI (SHAP)",
        "Transparent attribution of global delivery-risk drivers, feature directions, and SLA diagnostics.",
    )

    shap_data = load_json_artifact("shap_global.json")
    meta = load_json_artifact("model_metadata.json")
    if not shap_data:
        st.error("SHAP artifact missing. Run `python scripts/run_training.py` first.")
        return

    st.markdown(
        f"""
        <div class="nx-callout warn">
            <strong>Methodological Caveat:</strong> {shap_data['caveat']}
        </div>
        """,
        unsafe_allow_html=True,
    )

    grouped = shap_data["grouped_importance"]
    top_group = grouped[0] if grouped else {"feature_group": "-", "share_pct": 0}
    k1, k2, k3, k4 = st.columns(4)
    with k1:
        render_kpi_card("Explained Model", shap_data.get("explained_model", "-").replace("_", " ").title(), shap_data["method"], "navy")
    with k2:
        render_kpi_card("Top Driver", top_group["feature_group"].replace("_", " ").title(), f"{top_group['share_pct']:.1f}% of global |SHAP|", "crimson")
    with k3:
        render_kpi_card("Sample Size", f"{shap_data['sample_size']:,}", "Chronological test orders", "")
    with k4:
        render_kpi_card("Base Value (Log-Odds)", f"{shap_data['base_value_log_odds']:.4f}", "Expected model baseline", "teal")

    col_l, col_r = st.columns(2)
    with col_l:
        gdf = pd.DataFrame(grouped[:12]).sort_values("share_pct", ascending=True)
        fig_g = go.Figure(
            go.Bar(
                y=gdf["feature_group"],
                x=gdf["share_pct"],
                orientation="h",
                marker_color=NAVY,
                text=[f"{v:.1f}%" for v in gdf["share_pct"]],
                textposition="outside",
            )
        )
        fig_g.update_layout(xaxis=dict(title="Share of Total Mean |SHAP| (%)", range=[0, max(gdf["share_pct"]) * 1.25]), hovermode="y")
        st.plotly_chart(style_fig(fig_g, "Grouped Business Attribute Importance (%)", 400), use_container_width=True)

    with col_r:
        edf = pd.DataFrame(shap_data["top_encoded_features"][:15]).sort_values("mean_abs_shap", ascending=True)
        fig_e = go.Figure(
            go.Bar(
                y=edf["feature"],
                x=edf["mean_signed_shap"],
                orientation="h",
                marker_color=[CRIMSON if v > 0 else TEAL for v in edf["mean_signed_shap"]],
                text=[f"{v:+.3f}" for v in edf["mean_signed_shap"]],
                textposition="outside",
            )
        )
        fig_e.update_layout(xaxis_title="Mean Signed SHAP (Log-Odds Direction)", hovermode="y")
        st.plotly_chart(style_fig(fig_e, "Directional Effect of Top Encoded Features", 400), use_container_width=True)

    # Interactive Beeswarm Plot
    bee = shap_data.get("beeswarm", [])
    if bee:
        st.markdown("### SHAP Summary Distribution (Beeswarm Sample)")
        fig_bee = go.Figure()
        for idx, item in enumerate(reversed(bee)):
            fig_bee.add_trace(
                go.Scatter(
                    x=item["shap_values"],
                    y=[item["feature"]] * len(item["shap_values"]),
                    mode="markers",
                    showlegend=False,
                    marker=dict(
                        size=5,
                        color=item["feature_values_norm"],
                        colorscale=[[0, PRIMARY], [0.5, "#A855F7"], [1, CRIMSON]],
                        opacity=0.65,
                        showscale=(idx == 0),
                        colorbar=dict(title="Feature Value<br>(Low → High)", thickness=12) if idx == 0 else None,
                    ),
                    hovertemplate=f"<b>{item['feature']}</b><br>SHAP: %{{x:.4f}}<extra></extra>",
                )
            )
        fig_bee.add_vline(x=0, line_dash="dash", line_color="#64748B")
        fig_bee.update_layout(xaxis_title="SHAP Value (Impact on Late Delivery Log-Odds)", hovermode="closest")
        st.plotly_chart(style_fig(fig_bee, "Top 12 Features — Instance-Level SHAP Impact", 430), use_container_width=True)

    # Diagnostic breakdown by shipping mode
    if meta and meta.get("test_diagnostics_by_shipping_mode"):
        st.markdown("### Predicted vs. Observed Late Rate by Shipping Mode (Test Set)")
        diag_df = pd.DataFrame(meta["test_diagnostics_by_shipping_mode"])
        st.dataframe(diag_df, use_container_width=True, hide_index=True)
