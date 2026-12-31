"""CLI entrypoint to run the NEXCHAIN AI data ingestion, cleaning, and SQL pipeline."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.data_pipeline.pipeline import run_etl_pipeline


def main() -> None:
    parser = argparse.ArgumentParser(description="Run NEXCHAIN AI ETL Pipeline")
    parser.add_argument("--raw-path", type=str, default=None, help="Path to raw DataCo CSV")
    parser.add_argument("--db-url", type=str, default=None, help="SQLAlchemy database URL")
    parser.add_argument("--incremental", action="store_true", help="Append only new rows")
    args = parser.parse_args()

    result = run_etl_pipeline(
        raw_path=args.raw_path,
        db_url=args.db_url,
        incremental=args.incremental,
    )
    print(json.dumps(result["summary_kpis"], indent=2))
    print("DB stats:", json.dumps(result["database"], indent=2))
    print("Unmapped ISO-3 countries:", result["cleaning_audit"]["anomalies_handled"]["unmapped_country_iso3"])


if __name__ == "__main__":
    main()
