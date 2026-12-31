"""NEXCHAIN AI — Enterprise Streamlit Application Entrypoint."""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.theme import inject_enterprise_css  # noqa: E402
from app.views import (  # noqa: E402
    copilot,
    delivery_risk,
    executive,
    explainability,
    forecasting,
    profit_leakage,
    recommendations,
    regional,
)
from src.logger import get_logger  # noqa: E402

logger = get_logger(__name__)

st.set_page_config(
    page_title="NEXCHAIN AI — Supply Chain Intelligence",
    page_icon="◈",
    layout="wide",
    initial_sidebar_state="expanded",
)

inject_enterprise_css()

PAGES = {
    "Executive Intelligence": executive.render,
    "AI Delivery Risk Prediction": delivery_risk.render,
    "Explainable AI (SHAP)": explainability.render,
    "Profit Leakage Intelligence": profit_leakage.render,
    "Demand Forecasting Engine": forecasting.render,
    "Regional Supply Chain": regional.render,
    "AI Supply Chain Copilot": copilot.render,
    "Business Recommendations": recommendations.render,
}

with st.sidebar:
    st.markdown(
        """
        <div style="padding: 6px 4px 14px 4px;">
            <div style="font-size: 1.25rem; font-weight: 700; letter-spacing: -0.02em; color: #FFFFFF;">
                Nexchain <span style="font-size:0.72rem; color:#93C5FD; font-weight:600;">AI</span>
            </div>
            <div style="font-size: 0.76rem; color: #94A3B8; margin-top: 2px;">
                Logistics Intelligence
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.markdown("---")
    selected_page = st.radio("Navigation", list(PAGES.keys()), label_visibility="collapsed")
    st.markdown("---")
    st.markdown(
        """
        <div style="font-size: 0.75rem; color: #94A3B8; line-height: 1.5;">
            <strong style="color: #E2E8F0;">Data Source</strong><br/>
            DataCo Smart Supply Chain<br/>
            (Mendeley DOI: 10.17632/8gx2fvg2k6.5)<br/>
            180,519 line items · 65,752 orders<br/>
            Jan 2015 – Jan 2018<br/><br/>
            <strong style="color: #E2E8F0;">Architecture</strong><br/>
            SQLite/PostgreSQL · FastAPI · Scikit-learn · XGBoost · LightGBM · SHAP · Statsmodels
        </div>
        """,
        unsafe_allow_html=True,
    )

try:
    PAGES[selected_page]()
except FileNotFoundError as exc:
    logger.warning("UI missing artifact: %s", exc)
    st.error("Required processed data or model artifacts are missing.")
    st.info("Run `python scripts/run_pipeline.py`, `python scripts/run_training.py`, and `python scripts/run_forecasting.py`.")
except Exception as exc:
    logger.error("Unhandled UI error on page '%s': %s", selected_page, exc)
    st.error("An unexpected error occurred while rendering this page. Check `logs/nexchain.log` for details.")
