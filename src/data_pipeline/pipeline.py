"""End-to-end ETL pipeline orchestrating ingestion, validation, cleaning, and storage."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from src.config import settings
from src.data_pipeline.cleaning import clean_dataset
from src.data_pipeline.ingestion import load_raw_csv
from src.data_pipeline.validation import validate_raw_dataset
from src.database.loader import load_clean_data_to_db
from src.logger import get_logger

logger = get_logger(__name__)


def run_etl_pipeline(
    raw_path: Path | str | None = None,
    db_url: str | None = None,
    incremental: bool = False,
) -> dict[str, Any]:
    """Run raw -> validated -> cleaned -> analytical database pipeline."""
    settings.ensure_dirs()

    raw_df = load_raw_csv(raw_path)
    validation = validate_raw_dataset(raw_df)
    if not validation.is_valid:
        logger.warning("Raw validation reported issues: %s", validation.warnings)

    clean_df, audit = clean_dataset(raw_df)

    # Save cleaned analytical layer to Parquet (fast columnar reads) + CSV sample metadata
    clean_parquet = settings.processed_dir / "orders_clean.parquet"
    try:
        clean_df.to_parquet(clean_parquet, index=False)
        logger.info("Saved cleaned parquet to %s", clean_parquet)
    except Exception as exc:
        logger.warning("Parquet export failed (%s); falling back to pickle/CSV.", exc)
        clean_df.to_csv(settings.processed_dir / "orders_clean.csv", index=False)

    # Persist validation & cleaning audit reports
    report_payload = {
        "validation": validation.to_dict(),
        "cleaning_audit": audit,
        "summary_kpis": {
            "total_order_items": int(len(clean_df)),
            "total_unique_orders": int(clean_df["order_id"].nunique()),
            "total_gross_sales": round(float(clean_df["gross_sales"].sum()), 2),
            "total_net_sales": round(float(clean_df["net_sales"].sum()), 2),
            "total_discount": round(float(clean_df["discount_amount"].sum()), 2),
            "total_profit": round(float(clean_df["order_profit"].sum()), 2),
            "profit_margin_net_pct": round(
                float(clean_df["order_profit"].sum() / clean_df["net_sales"].sum() * 100.0), 2
            ),
            "late_delivery_rate_all_pct": round(
                float(clean_df["late_delivery_risk"].mean() * 100.0), 2
            ),
            "late_delivery_rate_active_pct": round(
                float(
                    clean_df.loc[clean_df["is_canceled_or_fraud"] == 0, "late_delivery_risk"].mean()
                    * 100.0
                ),
                2,
            ),
            "loss_making_items": int(clean_df["is_loss_making"].sum()),
            "total_loss_amount": round(
                float(clean_df.loc[clean_df["order_profit"] < 0, "order_profit"].sum()), 2
            ),
        },
    }
    report_path = settings.processed_dir / "data_quality_report.json"
    report_path.write_text(json.dumps(report_payload, indent=2), encoding="utf-8")

    # Load normalized relational schema + analytical SQL views
    target_db_url = db_url or settings.db_url
    db_stats = load_clean_data_to_db(clean_df, db_url=target_db_url, incremental=incremental)
    report_payload["database"] = db_stats

    # Update saved report with DB stats
    report_path.write_text(json.dumps(report_payload, indent=2), encoding="utf-8")
    logger.info("ETL pipeline finished cleanly | DB=%s", db_stats)
    return report_payload
