"""Page 8: Business Recommendations Engine — Evidence-Based Operational Actions."""

from __future__ import annotations

import streamlit as st

from app.data_access import load_clean_orders, load_json_artifact
from app.theme import render_page_header
from src.analytics.recommendations import generate_recommendations


def render() -> None:
    render_page_header(
        "Evidence-Based Business Recommendations",
        "Prioritized operational interventions backed strictly by verified DataCo metrics, model diagnostics, and explicit evidence caveats.",
    )

    df = load_clean_orders()
    fc = load_json_artifact("forecast_artifacts.json")
    mm = load_json_artifact("model_metadata.json")
    recs = generate_recommendations(df, forecast_artifacts=fc, model_metadata=mm)

    priority_filter = st.multiselect(
        "Filter by Priority",
        ["Critical", "High", "Medium"],
        default=["Critical", "High", "Medium"],
    )
    filtered = [r for r in recs if r["priority"] in priority_filter]

    if not filtered:
        st.info("No recommendations match the selected priority filter.")
        return

    for rec in filtered:
        badge_cls = {
            "Critical": "nx-badge-critical",
            "High": "nx-badge-high",
            "Medium": "nx-badge-medium",
        }.get(rec["priority"], "nx-badge-medium")

        st.markdown(
            f"""
            <div class="nx-card">
                <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:8px;">
                    <div style="font-weight:700; color:#0B1F3A; font-size:1.02rem;">
                        {rec['id']} · {rec['category']}
                    </div>
                    <span class="nx-badge {badge_cls}">{rec['priority']}</span>
                </div>
                <p style="margin:4px 0;"><strong>Finding:</strong> {rec['finding']}</p>
                <p style="margin:4px 0;"><strong>Supporting Metric:</strong> {rec['supporting_metric']}</p>
                <p style="margin:4px 0;"><strong>Business Impact:</strong> {rec['business_impact']}</p>
                <p style="margin:4px 0; color:#1E3A8A;"><strong>Suggested Action:</strong> {rec['suggested_action']}</p>
                <p style="margin:6px 0 0 0; font-size:0.82rem; color:#64748B;">
                    <strong>Confidence / Limitation:</strong> {rec['confidence_limitation']}
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )
