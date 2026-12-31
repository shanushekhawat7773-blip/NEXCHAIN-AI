"""SHAP explainability for global feature importance and local order-level attribution."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sklearn.pipeline import Pipeline

from src.logger import get_logger

logger = get_logger(__name__)


def _clean_feature_label(raw_name: str) -> str:
    """Convert ColumnTransformer output names into human-readable labels."""
    label = raw_name
    for prefix in ("num__", "cat__"):
        if label.startswith(prefix):
            label = label[len(prefix):]
    return label.replace("_", " ").strip()


def _base_feature_group(raw_name: str, categorical_cols: list[str]) -> str:
    """Map one-hot encoded column back to its parent feature name."""
    stripped = raw_name.replace("num__", "").replace("cat__", "")
    for col in categorical_cols:
        if stripped.startswith(f"{col}_"):
            return col
    return stripped


def compute_global_shap(
    pipeline: Pipeline,
    X_sample: pd.DataFrame,
    categorical_cols: list[str],
    max_samples: int = 1500,
) -> dict[str, Any]:
    """Compute global SHAP importance and signed direction on a sample of orders."""
    import shap

    preprocessor = pipeline.named_steps["preprocessor"]
    model = pipeline.named_steps["model"]

    if len(X_sample) > max_samples:
        X_sub = X_sample.sample(n=max_samples, random_state=42)
    else:
        X_sub = X_sample

    Xt = preprocessor.transform(X_sub)
    if hasattr(Xt, "toarray"):
        Xt_dense = Xt.toarray()
    else:
        Xt_dense = np.asarray(Xt, dtype=float)

    feature_names = list(preprocessor.get_feature_names_out())
    clean_names = [_clean_feature_label(f) for f in feature_names]

    model_cls = type(model).__name__.lower()
    if any(k in model_cls for k in ("xgb", "lgbm", "lightgbm", "forest", "tree", "gradientboosting")):
        explainer = shap.TreeExplainer(model)
        sv = explainer.shap_values(Xt_dense)
        if isinstance(sv, list):
            shap_vals = np.asarray(sv[1], dtype=float)
        elif sv.ndim == 3:
            shap_vals = np.asarray(sv[:, :, 1], dtype=float)
        else:
            shap_vals = np.asarray(sv, dtype=float)
        base_val = explainer.expected_value
        if isinstance(base_val, (list, np.ndarray)):
            base_value = float(np.ravel(base_val)[-1])
        else:
            base_value = float(base_val)
        method = "SHAP TreeExplainer"
    else:
        bg = Xt_dense[: min(200, len(Xt_dense))]
        explainer = shap.LinearExplainer(model, bg)
        shap_vals = np.asarray(explainer.shap_values(Xt_dense), dtype=float)
        base_value = float(np.ravel(explainer.expected_value)[0])
        method = "SHAP LinearExplainer"

    mean_abs = np.mean(np.abs(shap_vals), axis=0)
    mean_signed = np.mean(shap_vals, axis=0)

    # Top encoded feature-level impacts
    order = np.argsort(mean_abs)[::-1][:25]
    top_encoded = [
        {
            "feature": clean_names[i],
            "raw_feature": feature_names[i],
            "mean_abs_shap": round(float(mean_abs[i]), 5),
            "mean_signed_shap": round(float(mean_signed[i]), 5),
            "direction": "Increases Late Risk" if mean_signed[i] > 0 else "Decreases Late Risk",
        }
        for i in order
    ]

    # Grouped by original business attribute (sum |SHAP| per sample, then mean)
    group_map: dict[str, list[int]] = {}
    for idx, fn in enumerate(feature_names):
        g = _base_feature_group(fn, categorical_cols)
        group_map.setdefault(g, []).append(idx)

    grouped_list = []
    for grp, idxs in group_map.items():
        grp_sum = np.sum(shap_vals[:, idxs], axis=1)
        grouped_list.append(
            {
                "feature_group": grp,
                "mean_abs_shap": round(float(np.mean(np.abs(grp_sum))), 5),
                "mean_signed_shap": round(float(np.mean(grp_sum)), 5),
                "share_pct": 0.0,
            }
        )
    grouped_list.sort(key=lambda x: x["mean_abs_shap"], reverse=True)
    total_abs = sum(g["mean_abs_shap"] for g in grouped_list) or 1.0
    for g in grouped_list:
        g["share_pct"] = round(g["mean_abs_shap"] / total_abs * 100.0, 2)

    # Sample beeswarm payload for top 12 features (compact for JSON & Plotly)
    top_beeswarm_idx = order[:12]
    bee_sub = np.linspace(0, len(Xt_dense) - 1, min(300, len(Xt_dense)), dtype=int)
    beeswarm = []
    for i in top_beeswarm_idx:
        vals = Xt_dense[bee_sub, i]
        sv_i = shap_vals[bee_sub, i]
        v_min, v_max = float(np.min(vals)), float(np.max(vals))
        norm_vals = (vals - v_min) / (v_max - v_min + 1e-9)
        beeswarm.append(
            {
                "feature": clean_names[i],
                "shap_values": [round(float(x), 4) for x in sv_i],
                "feature_values_norm": [round(float(x), 3) for x in norm_vals],
            }
        )

    logger.info("Computed global SHAP (%s) on n=%d samples", method, len(X_sub))
    return {
        "method": method,
        "sample_size": int(len(X_sub)),
        "base_value_log_odds": round(base_value, 5),
        "grouped_importance": grouped_list,
        "top_encoded_features": top_encoded,
        "beeswarm": beeswarm,
        "caveat": (
            "SHAP values quantify statistical association with the model's log-odds output, "
            "not proven real-world causation."
        ),
    }


_EXPL_CACHE: dict[int, Any] = {}


def _get_cached_tree_explainer(model: Any) -> Any:
    import shap

    key = id(model)
    expl = _EXPL_CACHE.get(key)
    if expl is None:
        expl = shap.TreeExplainer(model)
        _EXPL_CACHE[key] = expl
    return expl


def explain_single_prediction(
    pipeline: Pipeline,
    X_row: pd.DataFrame,
    categorical_cols: list[str],
    top_k: int = 8,
) -> list[dict[str, Any]]:
    """Compute local SHAP contributions grouped by original business feature."""
    try:
        preprocessor = pipeline.named_steps["preprocessor"]
        model = pipeline.named_steps["model"]
        Xt = preprocessor.transform(X_row)
        Xt_dense = Xt.toarray() if hasattr(Xt, "toarray") else np.asarray(Xt, dtype=float)
        feature_names = list(preprocessor.get_feature_names_out())

        model_cls = type(model).__name__.lower()
        if any(k in model_cls for k in ("xgb", "lgbm", "lightgbm", "forest", "tree", "gradientboosting")):
            explainer = _get_cached_tree_explainer(model)
            sv = explainer.shap_values(Xt_dense)
            if isinstance(sv, list):
                row_sv = np.ravel(sv[1][0])
            elif np.asarray(sv).ndim == 3:
                row_sv = np.ravel(sv[0, :, 1])
            else:
                row_sv = np.ravel(sv[0])
        else:
            return []

        group_contrib: dict[str, float] = {}
        for idx, fn in enumerate(feature_names):
            grp = _base_feature_group(fn, categorical_cols)
            group_contrib[grp] = group_contrib.get(grp, 0.0) + float(row_sv[idx])

        ranked = sorted(group_contrib.items(), key=lambda kv: abs(kv[1]), reverse=True)[:top_k]
        results = []
        for feat, val in ranked:
            raw_val = X_row.iloc[0][feat] if feat in X_row.columns else ""
            if isinstance(raw_val, (float, np.floating)):
                disp_val = round(float(raw_val), 3)
            elif isinstance(raw_val, (int, np.integer)):
                disp_val = int(raw_val)
            else:
                disp_val = str(raw_val)
            results.append(
                {
                    "feature": feat,
                    "value": disp_val,
                    "shap_contribution": round(val, 4),
                    "effect": "Increases late risk" if val > 0 else "Reduces late risk",
                }
            )
        return results
    except Exception as exc:
        logger.warning("Local SHAP explanation fallback triggered: %s", exc)
        return []
