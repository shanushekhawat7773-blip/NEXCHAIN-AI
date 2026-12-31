"""Tests for profitability, regional intelligence, recommendations, and copilot."""

from __future__ import annotations

from pathlib import Path

from src.analytics.copilot import answer_supply_chain_question
from src.analytics.profitability import compute_profitability_analysis
from src.analytics.recommendations import generate_recommendations
from src.analytics.regional import compute_regional_intelligence
from src.data_pipeline.cleaning import clean_dataset
from src.database.loader import load_clean_data_to_db


def test_profitability_and_regional(sample_raw_df) -> None:
    clean_df, _ = clean_dataset(sample_raw_df)
    prof = compute_profitability_analysis(clean_df)
    assert prof["empty"] is False
    assert prof["summary"]["loss_making_items"] == 2
    assert prof["summary"]["total_loss_amount"] == -35.0
    assert len(prof["scenarios"]) == 3

    reg = compute_regional_intelligence(clean_df)
    assert reg["empty"] is False
    assert set(reg["country_summary"]["order_country_iso3"]) == {"FRA", "MEX"}


def test_recommendations_engine(sample_raw_df) -> None:
    clean_df, _ = clean_dataset(sample_raw_df)
    recs = generate_recommendations(clean_df)
    assert len(recs) >= 3
    for r in recs:
        assert r["finding"]
        assert r["supporting_metric"]
        assert r["suggested_action"]
        assert r["confidence_limitation"]


def test_copilot_grounded_and_empty_question(sample_raw_df, tmp_path: Path) -> None:
    clean_df, _ = clean_dataset(sample_raw_df)
    db_url = f"sqlite:///{(tmp_path / 'copilot_test.db').as_posix()}"
    load_clean_data_to_db(clean_df, db_url=db_url)

    empty_resp = answer_supply_chain_question("", db_url=db_url)
    assert empty_resp["data_backed"] is False

    mode_resp = answer_supply_chain_question("Which shipping mode performs best?", db_url=db_url)
    assert mode_resp["data_backed"] is True
    assert "vw_shipping_mode_comparison" in mode_resp["views_queried"]
    assert "First Class" in mode_resp["answer"]
