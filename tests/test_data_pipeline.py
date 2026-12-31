"""Tests for data ingestion, schema validation, and cleaning transformations."""

from __future__ import annotations

import pandas as pd
import pytest

from src.data_pipeline.cleaning import clean_dataset
from src.data_pipeline.ingestion import load_from_database, load_raw_csv
from src.data_pipeline.validation import validate_raw_dataset


def test_validate_raw_dataset_valid(sample_raw_df: pd.DataFrame) -> None:
    report = validate_raw_dataset(sample_raw_df)
    assert report.is_valid is True
    assert report.row_count == 6
    assert report.duplicate_full_rows == 0
    assert report.impossible_date_sequences == 0
    assert "95758" in report.numeric_state_anomalies
    assert report.whitespace_issue_counts["Category Name"] > 0


def test_validate_empty_dataset() -> None:
    report = validate_raw_dataset(pd.DataFrame())
    assert report.is_valid is False
    assert report.row_count == 0


def test_validate_impossible_date_sequence(sample_raw_df: pd.DataFrame) -> None:
    df = sample_raw_df.copy()
    df.loc[0, "shipping date (DateOrders)"] = "1/01/2016 10:00"
    report = validate_raw_dataset(df)
    assert report.impossible_date_sequences == 1


def test_clean_dataset_transformations(sample_raw_df: pd.DataFrame) -> None:
    clean_df, audit = clean_dataset(sample_raw_df)
    assert len(clean_df) == 6
    # Dropped redundant/masked columns
    for col in ("Product Description", "Customer Email", "Customer Password", "Product Status", "Benefit per order"):
        assert col not in clean_df.columns
    # Normalized whitespace
    assert (clean_df["category_name"] == "Cleats").all()
    assert (clean_df["product_name"] == "Test Product").all()
    assert "South of USA" in clean_df["order_region"].values
    # Spanish country normalization
    assert set(clean_df["order_country"].unique()) == {"France", "Mexico"}
    assert set(clean_df["order_country_iso3"].unique()) == {"FRA", "MEX"}
    # Missing value flags
    assert audit["imputed_or_flagged"]["customer_lname_filled_unknown"] == 1
    assert audit["imputed_or_flagged"]["order_zipcode_filled_unknown_and_flagged"] == 6
    # Numeric customer state flagged
    assert audit["anomalies_handled"]["numeric_customer_state_flagged"] == 1
    # Loss & canceled flags
    assert int(clean_df["is_loss_making"].sum()) == 2
    assert int(clean_df["is_canceled_or_fraud"].sum()) == 1


def test_clean_empty_raises() -> None:
    with pytest.raises(ValueError):
        clean_dataset(pd.DataFrame())


def test_load_missing_csv_raises() -> None:
    with pytest.raises(FileNotFoundError):
        load_raw_csv("nonexistent_file_12345.csv")


def test_load_from_database_blocks_non_select() -> None:
    with pytest.raises(ValueError):
        load_from_database("sqlite:///:memory:", "DROP TABLE fact_order_items")
