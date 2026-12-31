"""Full and incremental loader from cleaned dataframe to normalized relational DB."""

from __future__ import annotations

from typing import Any

import pandas as pd
from sqlalchemy import create_engine, text

from src.config import settings
from src.database.schema import create_indexes
from src.database.views import recreate_analytical_views
from src.logger import get_logger

logger = get_logger(__name__)


def _build_dimension_tables(df: pd.DataFrame) -> dict[str, pd.DataFrame]:
    dim_departments = (
        df[["department_id", "department_name"]]
        .drop_duplicates(subset=["department_id"])
        .sort_values("department_id")
        .reset_index(drop=True)
    )

    dim_categories = (
        df[["category_id", "category_name", "department_id"]]
        .drop_duplicates(subset=["category_id"])
        .sort_values("category_id")
        .reset_index(drop=True)
    )

    dim_products = (
        df[["product_card_id", "product_name", "category_id", "category_name", "department_id", "unit_price"]]
        .drop_duplicates(subset=["product_card_id"])
        .sort_values("product_card_id")
        .reset_index(drop=True)
    )

    dim_customers = (
        df[
            [
                "customer_id",
                "customer_segment",
                "customer_city",
                "customer_state",
                "customer_state_clean",
                "customer_country",
                "customer_zipcode",
                "customer_latitude",
                "customer_longitude",
            ]
        ]
        .drop_duplicates(subset=["customer_id"])
        .sort_values("customer_id")
        .reset_index(drop=True)
    )

    dim_orders = (
        df[
            [
                "order_id",
                "customer_id",
                "order_date",
                "order_year_month",
                "shipping_date",
                "payment_type",
                "shipping_mode",
                "delivery_status",
                "order_status",
                "market",
                "order_region",
                "order_country",
                "order_country_iso3",
                "order_state",
                "order_city",
                "order_zipcode",
                "order_zipcode_missing",
                "is_canceled_or_fraud",
            ]
        ]
        .drop_duplicates(subset=["order_id"])
        .sort_values("order_id")
        .reset_index(drop=True)
    )

    fact_order_items = df[
        [
            "order_item_id",
            "order_id",
            "product_card_id",
            "order_date",
            "order_year",
            "order_month",
            "order_year_month",
            "order_quarter",
            "order_day_of_week",
            "order_hour",
            "is_weekend",
            "days_for_shipping_real",
            "days_for_shipment_scheduled",
            "shipping_delay_days",
            "late_delivery_risk",
            "is_canceled_or_fraud",
            "quantity",
            "unit_price",
            "gross_sales",
            "discount_amount",
            "discount_rate",
            "net_sales",
            "order_profit",
            "profit_ratio",
            "computed_profit_margin",
            "implied_cost",
            "is_loss_making",
            "is_low_margin",
        ]
    ].copy()

    # Format timestamps cleanly as ISO strings for portable SQLite/PostgreSQL queries
    for tbl in (dim_orders, fact_order_items):
        for dt_col in ("order_date", "shipping_date"):
            if dt_col in tbl.columns:
                tbl[dt_col] = pd.to_datetime(tbl[dt_col]).dt.strftime("%Y-%m-%d %H:%M:%S")

    return {
        "dim_departments": dim_departments,
        "dim_categories": dim_categories,
        "dim_products": dim_products,
        "dim_customers": dim_customers,
        "dim_orders": dim_orders,
        "fact_order_items": fact_order_items,
    }


_PK_SELECT_SQL: dict[str, str] = {
    "dim_departments": "SELECT department_id FROM dim_departments",
    "dim_categories": "SELECT category_id FROM dim_categories",
    "dim_products": "SELECT product_card_id FROM dim_products",
    "dim_customers": "SELECT customer_id FROM dim_customers",
    "dim_orders": "SELECT order_id FROM dim_orders",
    "fact_order_items": "SELECT order_item_id FROM fact_order_items",
}


def _filter_new_rows(engine, table_name: str, pk_col: str, df: pd.DataFrame) -> pd.DataFrame:
    sql = _PK_SELECT_SQL.get(table_name)
    if sql is None:
        raise ValueError(f"Unsupported table for incremental load: {table_name}")
    try:
        with engine.connect() as conn:
            existing = pd.read_sql_query(text(sql), conn)
        existing_ids = set(existing[pk_col].tolist())
        return df[~df[pk_col].isin(existing_ids)].copy()
    except Exception:
        return df


def load_clean_data_to_db(
    clean_df: pd.DataFrame,
    db_url: str | None = None,
    incremental: bool = False,
) -> dict[str, Any]:
    """Load normalized dimension & fact tables and rebuild analytical SQL views."""
    target_url = db_url or settings.db_url
    engine = create_engine(target_url, future=True)

    tables = _build_dimension_tables(clean_df)
    pk_map = {
        "dim_departments": "department_id",
        "dim_categories": "category_id",
        "dim_products": "product_card_id",
        "dim_customers": "customer_id",
        "dim_orders": "order_id",
        "fact_order_items": "order_item_id",
    }

    row_counts: dict[str, int] = {}
    for table_name, tbl_df in tables.items():
        if incremental:
            to_write = _filter_new_rows(engine, table_name, pk_map[table_name], tbl_df)
            if not to_write.empty:
                to_write.to_sql(table_name, engine, if_exists="append", index=False, chunksize=5000)
            row_counts[table_name] = int(len(to_write))
        else:
            tbl_df.to_sql(table_name, engine, if_exists="replace", index=False, chunksize=5000)
            row_counts[table_name] = int(len(tbl_df))

    create_indexes(engine)
    views_created = recreate_analytical_views(engine)

    # Also compute total fact count for verification
    with engine.connect() as conn:
        total_facts = conn.execute(text("SELECT COUNT(*) FROM fact_order_items")).scalar_one()

    stats = {
        "db_url_type": engine.dialect.name,
        "mode": "incremental" if incremental else "full_replace",
        "rows_written": row_counts,
        "total_fact_rows": int(total_facts),
        "views_created": views_created,
    }
    logger.info(
        "Database load complete | dialect=%s | mode=%s | fact_rows=%d | views=%d",
        stats["db_url_type"],
        stats["mode"],
        stats["total_fact_rows"],
        len(views_created),
    )
    return stats
