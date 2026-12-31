"""Tests for leakage-free ML feature engineering, evaluation metrics, and live prediction."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.config import LEAKAGE_COLUMNS, settings
from src.data_pipeline.cleaning import clean_dataset
from src.ml.evaluate import evaluate_classifier, find_best_f1_threshold
from src.ml.features import (
    ALL_MODEL_FEATURES,
    engineer_order_features,
    filter_ml_cohort,
)
from src.ml.predict import predict_delivery_risk


def test_feature_engineering_has_no_leakage(sample_raw_df: pd.DataFrame) -> None:
    clean_df, _ = clean_dataset(sample_raw_df)
    cohort = filter_ml_cohort(clean_df)
    assert len(cohort) == 5  # CANCELED row excluded
    X = engineer_order_features(cohort)
    assert list(X.columns) == ALL_MODEL_FEATURES
    assert len(set(X.columns) & set(LEAKAGE_COLUMNS)) == 0
    assert "order_profit" not in X.columns


def test_evaluate_classifier_metrics() -> None:
    y_true = np.array([0, 0, 1, 1, 0, 1])
    y_prob = np.array([0.1, 0.3, 0.9, 0.8, 0.4, 0.6])
    metrics = evaluate_classifier(y_true, y_prob, threshold=0.5)
    assert metrics["roc_auc"] == 1.0
    assert metrics["f1"] == 1.0
    assert metrics["confusion_matrix"] == {"tn": 3, "fp": 0, "fn": 0, "tp": 3}
    thr = find_best_f1_threshold(y_true, y_prob)
    assert 0.25 <= thr <= 0.75


def test_predict_delivery_risk_artifact_if_trained() -> None:
    if not (settings.model_artifacts_dir / "delivery_risk_champion.joblib").exists():
        pytest.skip("Trained model artifact not present yet.")
    res = predict_delivery_risk(
        {
            "shipping_mode": "First Class",
            "market": "Europe",
            "order_region": "Western Europe",
            "customer_segment": "Consumer",
            "payment_type": "DEBIT",
            "department_name": "Fan Shop",
            "category_name": "Cleats",
            "customer_country": "United States",
            "customer_state_clean": "CA",
            "unit_price": 199.99,
            "quantity": 1,
            "discount_rate": 0.10,
            "order_date": "2017-10-15 14:00:00",
        }
    )
    assert 0.0 <= res["late_delivery_probability"] <= 1.0
    assert len(res["suggested_actions"]) >= 1
    assert "not a guarantee" in res["disclaimer"].lower()
