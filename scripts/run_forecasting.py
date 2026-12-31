"""CLI entrypoint to run the NEXCHAIN AI demand forecasting engine."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.analytics.forecasting import run_demand_forecasting


def main() -> None:
    payload = run_demand_forecasting()
    print("=== GLOBAL FULL HISTORY ===")
    print("Best model:", payload["global_full_history"]["best_model"])
    print(json.dumps(payload["global_full_history"]["leaderboard"], indent=2))
    print("\n=== GLOBAL STABLE PRE-OCT 2017 ===")
    print("Best model:", payload["global_stable_regime"]["best_model"])
    print(json.dumps(payload["global_stable_regime"]["leaderboard"], indent=2))
    print(f"\nEligible categories (>=24 mo): {payload['eligible_category_count']} | Modeled: {len(payload['category_summary'])} | Excluded: {payload['excluded_category_count']}")
    for row in payload["category_summary"][:8]:
        print(f"  {row['category_name']:24s} | {row['best_model']:22s} | WAPE={row['wape_pct']}% | fc_vs_rec={row['forecast_vs_recent_pct']:+.1f}% | full={row['spans_full_window']}")


if __name__ == "__main__":
    main()
