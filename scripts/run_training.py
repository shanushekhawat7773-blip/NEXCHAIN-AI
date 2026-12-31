"""CLI entrypoint to train, validate, explain, and persist ML delivery risk models."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.ml.train import train_delivery_risk_models


def main() -> None:
    metadata = train_delivery_risk_models()
    champ = metadata["champion_model"]
    print(f"Champion model: {champ}")
    for name, res in metadata["model_results"].items():
        tm = res["test_metrics_05"]
        print(
            f"  {name:22s} | ROC-AUC={tm['roc_auc']:.4f} | PR-AUC={tm['pr_auc']:.4f} "
            f"| F1={tm['f1']:.4f} | Prec={tm['precision']:.4f} | Rec={tm['recall']:.4f} | Brier={tm['brier_score']:.4f}"
        )
    print("SLA Ablation:", json.dumps(metadata["sla_ablation_test"]["metrics"], indent=2))
    print("Diagnostics by Shipping Mode:", json.dumps(metadata["test_diagnostics_by_shipping_mode"], indent=2))


if __name__ == "__main__":
    main()
