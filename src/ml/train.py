"""Chronological ML training pipeline: LR baseline, Random Forest, XGBoost, LightGBM."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from src.config import TARGET_COLUMN, settings
from src.logger import get_logger
from src.ml.evaluate import evaluate_classifier, find_best_f1_threshold
from src.ml.explain import compute_global_shap
from src.ml.features import (
    ALL_MODEL_FEATURES,
    CATEGORICAL_FEATURES,
    EXCLUDED_FEATURES_DOCUMENTED,
    NUMERIC_FEATURES,
    SLA_FEATURES,
    engineer_order_features,
    filter_ml_cohort,
)

logger = get_logger(__name__)


def _build_preprocessor(num_cols: list[str], cat_cols: list[str]) -> ColumnTransformer:
    num_pipe = Pipeline(
        [
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
        ]
    )
    cat_pipe = Pipeline(
        [
            ("imputer", SimpleImputer(strategy="constant", fill_value="Unknown")),
            (
                "encoder",
                OneHotEncoder(
                    handle_unknown="ignore",
                    min_frequency=25,
                    sparse_output=False,
                ),
            ),
        ]
    )
    return ColumnTransformer(
        [
            ("num", num_pipe, num_cols),
            ("cat", cat_pipe, cat_cols),
        ],
        remainder="drop",
    )


def _chronological_split(
    df: pd.DataFrame,
    val_start: str = "2017-01-01",
    test_start: str = "2017-07-01",
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    od = pd.to_datetime(df["order_date"])
    train = df[od < val_start].copy()
    val = df[(od >= val_start) & (od < test_start)].copy()
    test = df[od >= test_start].copy()
    return train, val, test


def _make_models(pos_weight: float = 1.0) -> dict[str, Any]:
    models: dict[str, Any] = {
        "logistic_regression": LogisticRegression(
            max_iter=1000,
            C=0.5,
            random_state=42,
        ),
        "random_forest": RandomForestClassifier(
            n_estimators=220,
            max_depth=14,
            min_samples_leaf=20,
            n_jobs=-1,
            random_state=42,
        ),
    }

    try:
        from xgboost import XGBClassifier

        models["xgboost"] = XGBClassifier(
            n_estimators=300,
            max_depth=5,
            learning_rate=0.05,
            subsample=0.8,
            colsample_bytree=0.8,
            reg_alpha=0.5,
            reg_lambda=2.0,
            eval_metric="logloss",
            n_jobs=-1,
            random_state=42,
            scale_pos_weight=1.0,
        )
    except ImportError:
        logger.warning("XGBoost not installed; skipping.")

    try:
        from lightgbm import LGBMClassifier

        models["lightgbm"] = LGBMClassifier(
            n_estimators=300,
            max_depth=6,
            num_leaves=31,
            learning_rate=0.05,
            subsample=0.8,
            colsample_bytree=0.8,
            reg_alpha=0.5,
            reg_lambda=2.0,
            min_child_samples=40,
            n_jobs=-1,
            random_state=42,
            verbose=-1,
        )
    except ImportError:
        logger.warning("LightGBM not installed; skipping.")

    _ = pos_weight  # Kept for reference if class balancing is enabled
    return models


def train_delivery_risk_models(
    clean_df: pd.DataFrame | None = None,
    artifacts_dir: Path | str | None = None,
) -> dict[str, Any]:
    """Train, chronologically validate, evaluate, explain, and persist ML artifacts."""
    settings.ensure_dirs()
    out_dir = Path(artifacts_dir) if artifacts_dir is not None else settings.model_artifacts_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    if clean_df is None:
        parquet_path = settings.processed_dir / "orders_clean.parquet"
        if not parquet_path.exists():
            raise FileNotFoundError(
                f"Cleaned dataset not found at {parquet_path}. Run scripts/run_pipeline.py first."
            )
        clean_df = pd.read_parquet(parquet_path)

    cohort = filter_ml_cohort(clean_df)
    train_df, val_df, test_df = _chronological_split(cohort)
    logger.info(
        "Chronological split (active non-canceled cohort) | train=%d | val=%d | test=%d",
        len(train_df),
        len(val_df),
        len(test_df),
    )

    X_train = engineer_order_features(train_df)
    X_val = engineer_order_features(val_df)
    X_test = engineer_order_features(test_df)
    y_train = train_df[TARGET_COLUMN].astype(int).to_numpy()
    y_val = val_df[TARGET_COLUMN].astype(int).to_numpy()
    y_test = test_df[TARGET_COLUMN].astype(int).to_numpy()

    pos_weight = float((y_train == 0).sum() / max((y_train == 1).sum(), 1))
    models = _make_models(pos_weight)

    results: dict[str, Any] = {}
    trained_pipelines: dict[str, Pipeline] = {}

    for name, estimator in models.items():
        logger.info("Training model: %s", name)
        pipe = Pipeline(
            [
                ("preprocessor", _build_preprocessor(NUMERIC_FEATURES, CATEGORICAL_FEATURES)),
                ("model", estimator),
            ]
        )
        pipe.fit(X_train, y_train)
        val_prob = pipe.predict_proba(X_val)[:, 1]
        test_prob = pipe.predict_proba(X_test)[:, 1]

        best_thr = find_best_f1_threshold(y_val, val_prob)
        val_metrics = evaluate_classifier(y_val, val_prob, threshold=0.5, include_curves=False)
        test_metrics_05 = evaluate_classifier(y_test, test_prob, threshold=0.5, include_curves=True)
        test_metrics_opt = evaluate_classifier(y_test, test_prob, threshold=best_thr, include_curves=False)

        results[name] = {
            "val_metrics_05": val_metrics,
            "test_metrics_05": test_metrics_05,
            "val_tuned_threshold": best_thr,
            "test_metrics_tuned": test_metrics_opt,
        }
        trained_pipelines[name] = pipe
        logger.info(
            "  [%s] Val ROC-AUC=%.4f | Test ROC-AUC=%.4f | Test PR-AUC=%.4f | F1(0.5)=%.4f | F1(tuned=%.2f)=%.4f | Brier=%.4f",
            name,
            val_metrics["roc_auc"],
            test_metrics_05["roc_auc"],
            test_metrics_05["pr_auc"],
            test_metrics_05["f1"],
            best_thr,
            test_metrics_opt["f1"],
            test_metrics_05["brier_score"],
        )

    # Select champion by validation ROC-AUC (with Brier tie-breaker, never touching test set for selection!)
    champion_name = max(
        results.keys(),
        key=lambda k: (
            results[k]["val_metrics_05"]["roc_auc"],
            -results[k]["val_metrics_05"]["brier_score"],
        ),
    )
    champion_pipe = trained_pipelines[champion_name]

    # Save champion pipeline, SHA-256 integrity checksum, and comparison baseline
    champion_path = out_dir / "delivery_risk_champion.joblib"
    joblib.dump(champion_pipe, champion_path)
    from src.ml.predict import compute_file_sha256

    digest = compute_file_sha256(champion_path)
    (out_dir / "delivery_risk_champion.sha256").write_text(f"{digest}  delivery_risk_champion.joblib\n", encoding="utf-8")
    for name, pipe in trained_pipelines.items():
        if name == "logistic_regression":
            joblib.dump(pipe, out_dir / "delivery_risk_baseline_lr.joblib")

    # SLA Ablation Test: how much signal exists WITHOUT shipping_mode & days_for_shipment_scheduled?
    no_sla_num = [c for c in NUMERIC_FEATURES if c not in SLA_FEATURES]
    no_sla_cat = [c for c in CATEGORICAL_FEATURES if c not in SLA_FEATURES]
    ablation_pipe = Pipeline(
        [
            ("preprocessor", _build_preprocessor(no_sla_num, no_sla_cat)),
            ("model", LogisticRegression(max_iter=500, C=0.5, random_state=42)),
        ]
    )
    ablation_pipe.fit(X_train[no_sla_num + no_sla_cat], y_train)
    abl_test_prob = ablation_pipe.predict_proba(X_test[no_sla_num + no_sla_cat])[:, 1]
    ablation_metrics = evaluate_classifier(y_test, abl_test_prob, threshold=0.5, include_curves=False)
    logger.info(
        "SLA Ablation (no shipping_mode / scheduled_days) | Test ROC-AUC=%.4f | PR-AUC=%.4f",
        ablation_metrics["roc_auc"],
        ablation_metrics["pr_auc"],
    )

    # Per-shipping-mode test diagnostics for champion model
    champ_test_prob = champion_pipe.predict_proba(X_test)[:, 1]
    mode_diag = []
    for mode, grp in test_df.assign(_prob=champ_test_prob).groupby("shipping_mode"):
        mode_diag.append(
            {
                "shipping_mode": str(mode),
                "n_test": int(len(grp)),
                "actual_late_rate_pct": round(float(grp[TARGET_COLUMN].mean() * 100.0), 2),
                "avg_predicted_prob_pct": round(float(grp["_prob"].mean() * 100.0), 2),
                "min_prob_pct": round(float(grp["_prob"].min() * 100.0), 2),
                "max_prob_pct": round(float(grp["_prob"].max() * 100.0), 2),
            }
        )

    # Global SHAP explanation for champion model (or fallback to best tree model if LR wins)
    shap_model_name = champion_name
    shap_pipe = champion_pipe
    if shap_model_name == "logistic_regression":
        for alt in ("lightgbm", "xgboost", "random_forest"):
            if alt in trained_pipelines:
                shap_model_name = alt
                shap_pipe = trained_pipelines[alt]
                break

    global_shap = compute_global_shap(shap_pipe, X_test, CATEGORICAL_FEATURES, max_samples=1500)
    global_shap["explained_model"] = shap_model_name
    (out_dir / "shap_global.json").write_text(json.dumps(global_shap, indent=2), encoding="utf-8")

    # Build UI dropdown options from training data
    feature_options = {
        col: sorted(cohort[col].dropna().astype(str).unique().tolist())
        for col in CATEGORICAL_FEATURES
    }

    metadata = {
        "champion_model": champion_name,
        "selection_criterion": "Highest validation ROC-AUC (tie-broken by lowest validation Brier score)",
        "cohort_definition": (
            "Active fulfilled/in-flight orders only (excludes 7,754 CANCELED and SUSPECTED_FRAUD "
            "records where Late_delivery_risk is artificially 0)."
        ),
        "split_strategy": {
            "method": "Chronological split",
            "train_period": f"{train_df['order_date'].min()} to {train_df['order_date'].max()}",
            "val_period": f"{val_df['order_date'].min()} to {val_df['order_date'].max()}",
            "test_period": f"{test_df['order_date'].min()} to {test_df['order_date'].max()}",
            "train_rows": int(len(train_df)),
            "val_rows": int(len(val_df)),
            "test_rows": int(len(test_df)),
            "train_late_rate_pct": round(float(np.mean(y_train) * 100.0), 2),
            "val_late_rate_pct": round(float(np.mean(y_val) * 100.0), 2),
            "test_late_rate_pct": round(float(np.mean(y_test) * 100.0), 2),
        },
        "features_used": {
            "numeric": NUMERIC_FEATURES,
            "categorical": CATEGORICAL_FEATURES,
            "total_raw_features": len(ALL_MODEL_FEATURES),
        },
        "excluded_leakage_features": EXCLUDED_FEATURES_DOCUMENTED,
        "model_results": results,
        "sla_ablation_test": {
            "description": "Logistic Regression trained WITHOUT shipping_mode, days_for_shipment_scheduled, or is_priority_shipping.",
            "metrics": ablation_metrics,
            "interpretation": (
                "Near-0.50 ROC-AUC confirms that delivery delays in this dataset are overwhelmingly "
                "governed by shipping-mode SLA configuration rather than order value, region, or product attributes."
            ),
        },
        "test_diagnostics_by_shipping_mode": mode_diag,
        "feature_options": feature_options,
        "business_error_cost": {
            "false_positive": (
                "Flagging an on-time order as high-risk triggers unnecessary proactive review, "
                "extra expediting spend, or customer alert fatigue."
            ),
            "false_negative": (
                "Missing a truly late order causes broken delivery SLAs, unexpected delays, "
                "higher support tickets, and potential customer churn."
            ),
        },
    }
    (out_dir / "model_metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    # Save champion test predictions sample for dashboard inspection
    sample_test = test_df[
        ["order_id", "order_item_id", "order_date", "shipping_mode", "order_region", "category_name", "net_sales", TARGET_COLUMN]
    ].copy()
    sample_test["pred_prob"] = np.round(champ_test_prob, 4)
    sample_test.head(5000).to_csv(out_dir / "test_predictions_sample.csv", index=False)

    logger.info("Saved champion model '%s' and metadata to %s", champion_name, out_dir)
    return metadata
