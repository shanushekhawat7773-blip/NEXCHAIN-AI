"""End-to-end Streamlit UI smoke tests rendering every page against real data."""

from __future__ import annotations

import pytest
from streamlit.testing.v1 import AppTest

from src.config import settings

PAGES = [
    "Executive Intelligence",
    "AI Delivery Risk Prediction",
    "Explainable AI (SHAP)",
    "Profit Leakage Intelligence",
    "Demand Forecasting Engine",
    "Regional Supply Chain",
    "AI Supply Chain Copilot",
    "Business Recommendations",
]


@pytest.mark.parametrize("page_name", PAGES)
def test_streamlit_page_renders_without_exception(page_name: str) -> None:
    if not (settings.processed_dir / "orders_clean.parquet").exists():
        pytest.skip("Processed data missing.")

    at = AppTest.from_file(str(settings.raw_data_path.parent.parent.parent / "app" / "main.py"), default_timeout=45)
    at.run()
    assert not at.exception, f"Initial load failed: {at.exception}"

    if page_name != PAGES[0]:
        at.radio[0].set_value(page_name).run()
        assert not at.exception, f"Page '{page_name}' raised exception: {at.exception}"
