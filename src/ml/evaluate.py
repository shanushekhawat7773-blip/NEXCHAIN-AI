"""Classification evaluation metrics, calibration curves, and ROC/PR curves."""

from __future__ import annotations

from typing import Any

import numpy as np
from sklearn.calibration import calibration_curve
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    log_loss,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)


def expected_calibration_error(y_true: np.ndarray, y_prob: np.ndarray, n_bins: int = 10) -> float:
    """Compute binned Expected Calibration Error (ECE)."""
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    n = len(y_true)
    for i in range(n_bins):
        mask = (y_prob >= bins[i]) & (y_prob < (bins[i + 1] if i < n_bins - 1 else 1.01))
        if np.any(mask):
            bin_acc = float(np.mean(y_true[mask]))
            bin_conf = float(np.mean(y_prob[mask]))
            ece += (np.sum(mask) / n) * abs(bin_acc - bin_conf)
    return float(ece)


def evaluate_classifier(
    y_true: np.ndarray,
    y_prob: np.ndarray,
    threshold: float = 0.5,
    include_curves: bool = True,
) -> dict[str, Any]:
    """Return comprehensive classification and probability-calibration metrics."""
    y_t = np.asarray(y_true, dtype=int)
    y_p = np.clip(np.asarray(y_prob, dtype=float), 1e-6, 1.0 - 1e-6)
    y_pred = (y_p >= threshold).astype(int)

    cm = confusion_matrix(y_t, y_pred, labels=[0, 1])
    tn, fp, fn, tp = (int(cm[0, 0]), int(cm[0, 1]), int(cm[1, 0]), int(cm[1, 1]))

    result: dict[str, Any] = {
        "threshold": round(float(threshold), 4),
        "n_samples": int(len(y_t)),
        "positive_rate": round(float(np.mean(y_t)), 4),
        "accuracy": round(float(accuracy_score(y_t, y_pred)), 4),
        "precision": round(float(precision_score(y_t, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_t, y_pred, zero_division=0)), 4),
        "f1": round(float(f1_score(y_t, y_pred, zero_division=0)), 4),
        "roc_auc": round(float(roc_auc_score(y_t, y_p)), 4),
        "pr_auc": round(float(average_precision_score(y_t, y_p)), 4),
        "brier_score": round(float(brier_score_loss(y_t, y_p)), 4),
        "log_loss": round(float(log_loss(y_t, y_p)), 4),
        "ece": round(expected_calibration_error(y_t, y_p), 4),
        "confusion_matrix": {"tn": tn, "fp": fp, "fn": fn, "tp": tp},
    }

    if include_curves:
        fpr, tpr, _ = roc_curve(y_t, y_p)
        prec, rec, _ = precision_recall_curve(y_t, y_p)
        # Downsample cleanly for JSON storage & fast dashboard rendering
        roc_idx = np.linspace(0, len(fpr) - 1, min(60, len(fpr)), dtype=int)
        pr_idx = np.linspace(0, len(prec) - 1, min(60, len(prec)), dtype=int)
        prob_true, prob_pred = calibration_curve(y_t, y_p, n_bins=10, strategy="uniform")
        result["roc_curve"] = {
            "fpr": [round(float(x), 4) for x in fpr[roc_idx]],
            "tpr": [round(float(x), 4) for x in tpr[roc_idx]],
        }
        result["pr_curve"] = {
            "recall": [round(float(x), 4) for x in rec[pr_idx]],
            "precision": [round(float(x), 4) for x in prec[pr_idx]],
        }
        result["calibration_curve"] = {
            "mean_predicted": [round(float(x), 4) for x in prob_pred],
            "fraction_positive": [round(float(x), 4) for x in prob_true],
        }
    return result


def find_best_f1_threshold(y_true: np.ndarray, y_prob: np.ndarray) -> float:
    """Find optimal probability threshold maximizing F1 on validation set."""
    y_t = np.asarray(y_true, dtype=int)
    y_p = np.asarray(y_prob, dtype=float)
    best_t, best_f1 = 0.5, -1.0
    for t in np.linspace(0.25, 0.75, 51):
        score = f1_score(y_t, (y_p >= t).astype(int), zero_division=0)
        if score > best_f1:
            best_f1 = score
            best_t = float(t)
    return round(best_t, 2)
