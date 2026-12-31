"""Cached data and artifact loaders for the Streamlit application."""

from __future__ import annotations

import json
from typing import Any

import pandas as pd
import streamlit as st

from src.config import settings
from src.database.queries import query_view


@st.cache_data(ttl=600, show_spinner=False)
def load_clean_orders() -> pd.DataFrame:
    parquet_path = settings.processed_dir / "orders_clean.parquet"
    if not parquet_path.exists():
        raise FileNotFoundError(
            f"Cleaned dataset not found at {parquet_path}. Run `python scripts/run_pipeline.py` first."
        )
    df = pd.read_parquet(parquet_path)
    df["order_date"] = pd.to_datetime(df["order_date"])
    return df


@st.cache_data(ttl=600, show_spinner=False)
def load_sql_view(view_name: str, limit: int | None = None) -> pd.DataFrame:
    return query_view(view_name, limit=limit)


@st.cache_data(ttl=300, show_spinner=False)
def load_json_artifact(filename: str) -> dict[str, Any] | None:
    path = settings.model_artifacts_dir / filename
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


@st.cache_data(ttl=300, show_spinner=False)
def load_data_quality_report() -> dict[str, Any] | None:
    path = settings.processed_dir / "data_quality_report.json"
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))
