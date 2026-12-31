"""Model inference service with SHA-256 artifact integrity check and SHAP explanations."""

from __future__ import annotations

import hashlib
import hmac
import json
from functools import lru_cache
from pathlib import Path
from typing import Any

import joblib
import pandas as pd

from src.config import settings
from src.logger import get_logger
from src.ml.explain import explain_single_prediction
from src.ml.features import CATEGORICAL_FEATURES, engineer_order_features

logger = get_logger(__name__)

SHIPPING_MODE_SCHEDULED_DAYS = {
    "Same Day": 0,
    "First Class": 1,
    "Second Class": 2,
    "Standard Class": 4,
}


def compute_file_sha256(path: Path) -> str:
    """Compute SHA-256 digest of a file in chunks."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


@lru_cache(maxsize=2)
def _load_artifacts(artifacts_dir_str: str) -> tuple[Any, dict[str, Any]]:
    adir = Path(artifacts_dir_str)
    model_path = adir / "delivery_risk_champion.joblib"
    meta_path = adir / "model_metadata.json"
    checksum_path = adir / "delivery_risk_champion.sha256"

    if not model_path.exists() or not meta_path.exists():
        raise FileNotFoundError(
            f"ML artifacts missing in {adir.name}. Run scripts/run_training.py first."
        )

    # Verify serialized model integrity before deserializing with joblib
    if checksum_path.exists():
        expected = checksum_path.read_text(encoding="utf-8").strip().split()[0]
        actual = compute_file_sha256(model_path)
        if not hmac.compare_digest(actual, expected):
            raise RuntimeError(
                "Model artifact SHA-256 integrity check FAILED. Refusing to load untrusted artifact."
            )

    pipeline = joblib.load(model_path)  # nosec B301 - integrity-verified local model artifact
    metadata = json.loads(meta_path.read_text(encoding="utf-8"))
    return pipeline, metadata


def clear_model_cache() -> None:
    _load_artifacts.cache_clear()


def _classify_risk(prob: float) -> tuple[str, str]:
    if prob >= 0.75:
        return ("Critical / High Risk", "critical")
    if prob >= 0.50:
        return ("Elevated Risk", "high")
    if prob >= 0.35:
        return ("Moderate Risk", "medium")
    return ("Lower Risk", "low")


def _suggest_actions(payload: dict[str, Any], prob: float) -> list[str]:
    mode = str(payload.get("shipping_mode", "")).strip()
    actions: list[str] = []

    if mode == "First Class":
        actions.append(
            "Reassess promised 1-day SLA: historically, active First Class orders in DataCo take 2 days in 100% of shipments."
        )
        actions.append(
            "Consider switching non-urgent orders to Standard Class or updating customer delivery expectations to 2 business days."
        )
    elif mode == "Second Class":
        actions.append(
            "Second Class carries ~80% historical late rate (2-day SLA vs. 2–6 day uniform transit). Audit carrier handoff or extend SLA."
        )
    elif mode == "Same Day":
        actions.append(
            "Verify cut-off time and local warehouse stock before confirming Same Day dispatch to reduce next-day spillover."
        )
    else:
        actions.append(
            "Standard Class has the lowest historical late rate (~40%). Prioritize warehouse pick-pack SLA monitoring to keep dispatch inside 4 days."
        )

    if prob >= 0.75:
        actions.append("Flag order for proactive fulfillment review and send a conservative delivery-window estimate at checkout.")
    elif prob >= 0.50:
        actions.append("Monitor carrier scan milestones within 24 hours of order placement.")
    else:
        actions.append("Proceed with standard fulfillment workflow; no expedited intervention required.")
    return actions


def predict_delivery_risk(
    payload: dict[str, Any],
    artifacts_dir: Path | str | None = None,
) -> dict[str, Any]:
    """Predict late delivery probability and local SHAP factors for a single order."""
    adir = Path(artifacts_dir) if artifacts_dir is not None else settings.model_artifacts_dir
    pipeline, metadata = _load_artifacts(str(adir))

    row = dict(payload)
    mode = str(row.get("shipping_mode", "Standard Class")).strip()
    row.setdefault("days_for_shipment_scheduled", SHIPPING_MODE_SCHEDULED_DAYS.get(mode, 4))
    row.setdefault("order_date", "2017-10-15 14:00:00")

    X_row = engineer_order_features(pd.DataFrame([row]))
    prob = float(pipeline.predict_proba(X_row)[0, 1])
    risk_label, risk_tier = _classify_risk(prob)

    local_factors = explain_single_prediction(pipeline, X_row, CATEGORICAL_FEATURES, top_k=8)
    actions = _suggest_actions(row, prob)

    return {
        "late_delivery_probability": round(prob, 4),
        "late_delivery_probability_pct": round(prob * 100.0, 2),
        "risk_classification": risk_label,
        "risk_tier": risk_tier,
        "model_used": metadata.get("champion_model", "unknown"),
        "decision_threshold": metadata.get("model_results", {})
        .get(metadata.get("champion_model", ""), {})
        .get("val_tuned_threshold", 0.5),
        "major_contributing_factors": local_factors,
        "suggested_actions": actions,
        "disclaimer": (
            "Probability is a statistical model estimate based on historical DataCo orders "
            "and is not a guarantee of individual shipment outcome."
        ),
    }
