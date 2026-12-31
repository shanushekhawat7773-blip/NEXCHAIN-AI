"""Tests for normalized SQLite schema, analytical SQL views, incremental load, and safe queries."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from src.data_pipeline.cleaning import clean_dataset
from src.database.loader import load_clean_data_to_db
from src.database.queries import ALLOWED_VIEWS, query_kpis_filtered, query_view


def test_db_load_and_views(sample_raw_df: pd.DataFrame, tmp_path: Path) -> None:
    clean_df, _ = clean_dataset(sample_raw_df)
    db_url = f"sqlite:///{(tmp_path / 'test_nexchain.db').as_posix()}"
    stats = load_clean_data_to_db(clean_df, db_url=db_url, incremental=False)
    assert stats["total_fact_rows"] == 6
    assert len(stats["views_created"]) == 9

    # Incremental re-load with identical records should insert 0 duplicates
    stats_inc = load_clean_data_to_db(clean_df, db_url=db_url, incremental=True)
    assert stats_inc["rows_written"]["fact_order_items"] == 0
    assert stats_inc["total_fact_rows"] == 6

    # Verify KPI calculation matches exact dataframe math
    kpis = query_kpis_filtered(db_url=db_url)
    assert kpis["total_orders"] == 6
    assert kpis["total_order_items"] == 6
    assert kpis["total_revenue"] == pytest.approx(float(clean_df["net_sales"].sum()), abs=0.01)
    assert kpis["total_profit"] == pytest.approx(float(clean_df["order_profit"].sum()), abs=0.01)
    assert kpis["loss_making_orders"] == 2

    # Filtered KPI query works safely
    kpis_filtered = query_kpis_filtered(shipping_modes=["First Class"], db_url=db_url)
    assert kpis_filtered["total_orders"] == 2

    # Every allowlisted view executes cleanly
    for view_name in ALLOWED_VIEWS:
        vdf = query_view(view_name, db_url=db_url)
        assert isinstance(vdf, pd.DataFrame)


def test_query_view_rejects_injection(tmp_path: Path) -> None:
    db_url = f"sqlite:///{(tmp_path / 'test_nexchain.db').as_posix()}"
    with pytest.raises(ValueError):
        query_view("fact_order_items; DROP TABLE dim_orders;--", db_url=db_url)
