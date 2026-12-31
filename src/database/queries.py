"""Safe, parameterized SQL query layer with cached connection pooling."""

from __future__ import annotations

import time
from functools import lru_cache
from typing import Any

import pandas as pd
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from src.config import settings
from src.database.views import ANALYTICAL_VIEWS

ALLOWED_VIEWS = frozenset(ANALYTICAL_VIEWS.keys())

# Static per-view query maps avoid dynamic SQL identifier interpolation
_VIEW_SELECT_SQL: dict[str, str] = {
    "vw_monthly_delivery_performance": "SELECT * FROM vw_monthly_delivery_performance",
    "vw_regional_order_performance": "SELECT * FROM vw_regional_order_performance",
    "vw_shipping_mode_comparison": "SELECT * FROM vw_shipping_mode_comparison",
    "vw_product_category_profitability": "SELECT * FROM vw_product_category_profitability",
    "vw_late_delivery_rate": "SELECT * FROM vw_late_delivery_rate",
    "vw_order_level_profit_loss": "SELECT * FROM vw_order_level_profit_loss",
    "vw_customer_segment_performance": "SELECT * FROM vw_customer_segment_performance",
    "vw_demand_trends": "SELECT * FROM vw_demand_trends",
    "vw_high_risk_shipment_analysis": "SELECT * FROM vw_high_risk_shipment_analysis",
}

_VIEW_COUNT_SQL: dict[str, str] = {
    "vw_monthly_delivery_performance": "SELECT COUNT(*) FROM vw_monthly_delivery_performance",
    "vw_regional_order_performance": "SELECT COUNT(*) FROM vw_regional_order_performance",
    "vw_shipping_mode_comparison": "SELECT COUNT(*) FROM vw_shipping_mode_comparison",
    "vw_product_category_profitability": "SELECT COUNT(*) FROM vw_product_category_profitability",
    "vw_late_delivery_rate": "SELECT COUNT(*) FROM vw_late_delivery_rate",
    "vw_order_level_profit_loss": "SELECT COUNT(*) FROM vw_order_level_profit_loss",
    "vw_customer_segment_performance": "SELECT COUNT(*) FROM vw_customer_segment_performance",
    "vw_demand_trends": "SELECT COUNT(*) FROM vw_demand_trends",
    "vw_high_risk_shipment_analysis": "SELECT COUNT(*) FROM vw_high_risk_shipment_analysis",
}


@lru_cache(maxsize=8)
def _cached_engine(db_url: str) -> Engine:
    """Reuse SQLAlchemy engine instances safely across requests."""
    connect_args: dict[str, Any] = {}
    if db_url.startswith("sqlite"):
        connect_args = {"timeout": 15, "check_same_thread": False}
    return create_engine(
        db_url,
        future=True,
        pool_pre_ping=True,
        connect_args=connect_args,
    )


def get_engine(db_url: str | None = None) -> Engine:
    return _cached_engine(db_url or settings.db_url)


_KPI_CACHE: dict[tuple[Any, ...], tuple[float, dict[str, Any]]] = {}
_KPI_CACHE_TTL_SEC = 60.0


def dispose_engines() -> None:
    """Dispose cached engines and KPI cache cleanly (useful on shutdown or in tests)."""
    _cached_engine.cache_clear()
    _KPI_CACHE.clear()


def clear_kpi_cache() -> None:
    _KPI_CACHE.clear()


def query_view(
    view_name: str,
    limit: int | None = None,
    offset: int = 0,
    db_url: str | None = None,
) -> pd.DataFrame:
    """Safely fetch rows from an allowlisted analytical SQL view using static SQL."""
    base_sql = _VIEW_SELECT_SQL.get(view_name)
    if base_sql is None:
        raise ValueError(f"View '{view_name}' is not in the allowlist: {sorted(ALLOWED_VIEWS)}")
    params: dict[str, Any] = {}
    sql = base_sql
    if limit is not None:
        safe_limit = max(1, min(int(limit), 50000))
        safe_offset = max(0, min(int(offset), 500000))
        sql = f"{base_sql} LIMIT :limit OFFSET :offset"
        params = {"limit": safe_limit, "offset": safe_offset}
    engine = get_engine(db_url)
    with engine.connect() as conn:
        return pd.read_sql_query(text(sql), conn, params=params)


def query_view_paginated(
    view_name: str,
    limit: int = 100,
    offset: int = 0,
    db_url: str | None = None,
) -> tuple[int, pd.DataFrame]:
    """Return total row count and a paginated slice from an allowlisted SQL view."""
    count_sql = _VIEW_COUNT_SQL.get(view_name)
    select_sql = _VIEW_SELECT_SQL.get(view_name)
    if count_sql is None or select_sql is None:
        raise ValueError(f"View '{view_name}' is not in the allowlist: {sorted(ALLOWED_VIEWS)}")
    safe_limit = max(1, min(int(limit), 5000))
    safe_offset = max(0, min(int(offset), 500000))
    engine = get_engine(db_url)
    with engine.connect() as conn:
        total = int(conn.execute(text(count_sql)).scalar_one())
        df = pd.read_sql_query(
            text(f"{select_sql} LIMIT :limit OFFSET :offset"),
            conn,
            params={"limit": safe_limit, "offset": safe_offset},
        )
    return total, df


def query_kpis_filtered(
    date_start: str | None = None,
    date_end: str | None = None,
    regions: list[str] | None = None,
    shipping_modes: list[str] | None = None,
    categories: list[str] | None = None,
    segments: list[str] | None = None,
    delivery_statuses: list[str] | None = None,
    db_url: str | None = None,
) -> dict[str, Any]:
    """Compute executive KPIs directly via parameterized SQL (with 60s TTL cache)."""
    cache_key = (
        db_url or settings.db_url,
        date_start,
        date_end,
        tuple(sorted(regions)) if regions else None,
        tuple(sorted(shipping_modes)) if shipping_modes else None,
        tuple(sorted(categories)) if categories else None,
        tuple(sorted(segments)) if segments else None,
        tuple(sorted(delivery_statuses)) if delivery_statuses else None,
    )
    now = time.monotonic()
    cached = _KPI_CACHE.get(cache_key)
    if cached and (now - cached[0]) < _KPI_CACHE_TTL_SEC:
        return dict(cached[1])

    clauses: list[str] = ["1=1"]
    params: dict[str, Any] = {}

    if date_start:
        clauses.append("f.order_date >= :date_start")
        params["date_start"] = f"{date_start} 00:00:00"
    if date_end:
        clauses.append("f.order_date <= :date_end")
        params["date_end"] = f"{date_end} 23:59:59"

    def _add_in_clause(col_expr: str, values: list[str] | None, prefix: str) -> None:
        if not values:
            return
        safe_vals = values[:100]  # Bound parameter list size
        placeholders = []
        for idx, val in enumerate(safe_vals):
            key = f"{prefix}_{idx}"
            placeholders.append(f":{key}")
            params[key] = str(val)
        clauses.append(f"{col_expr} IN ({', '.join(placeholders)})")

    _add_in_clause("o.order_region", regions, "reg")
    _add_in_clause("o.shipping_mode", shipping_modes, "ship")
    _add_in_clause("p.category_name", categories, "cat")
    _add_in_clause("c.customer_segment", segments, "seg")
    _add_in_clause("o.delivery_status", delivery_statuses, "dst")

    where_sql = " AND ".join(clauses)
    sql = f"""
        SELECT
            COUNT(DISTINCT f.order_id) AS total_orders,
            COUNT(f.order_item_id) AS total_order_items,
            ROUND(COALESCE(SUM(f.gross_sales), 0), 2) AS gross_sales,
            ROUND(COALESCE(SUM(f.net_sales), 0), 2) AS total_revenue,
            ROUND(COALESCE(SUM(f.order_profit), 0), 2) AS total_profit,
            ROUND(COALESCE(SUM(f.discount_amount), 0), 2) AS total_discount,
            ROUND(CASE WHEN SUM(f.net_sales) > 0 THEN SUM(f.order_profit) * 100.0 / SUM(f.net_sales) ELSE 0 END, 2) AS profit_margin_pct,
            ROUND(CASE WHEN COUNT(DISTINCT f.order_id) > 0 THEN SUM(f.net_sales) * 1.0 / COUNT(DISTINCT f.order_id) ELSE 0 END, 2) AS avg_order_value,
            ROUND(COALESCE(AVG(f.late_delivery_risk) * 100.0, 0), 2) AS late_delivery_rate_pct,
            ROUND(CASE
                WHEN SUM(CASE WHEN f.is_canceled_or_fraud = 0 THEN 1 ELSE 0 END) > 0
                THEN SUM(CASE WHEN f.is_canceled_or_fraud = 0 AND f.late_delivery_risk = 1 THEN 1 ELSE 0 END) * 100.0
                     / SUM(CASE WHEN f.is_canceled_or_fraud = 0 THEN 1 ELSE 0 END)
                ELSE 0 END, 2) AS active_late_rate_pct,
            ROUND(CASE
                WHEN SUM(CASE WHEN f.is_canceled_or_fraud = 0 THEN 1 ELSE 0 END) > 0
                THEN SUM(CASE WHEN f.is_canceled_or_fraud = 0 AND f.late_delivery_risk = 0 THEN 1 ELSE 0 END) * 100.0
                     / SUM(CASE WHEN f.is_canceled_or_fraud = 0 THEN 1 ELSE 0 END)
                ELSE 0 END, 2) AS on_time_delivery_rate_pct,
            ROUND(COALESCE(AVG(f.days_for_shipping_real), 0), 2) AS avg_delivery_days,
            COALESCE(SUM(f.is_loss_making), 0) AS loss_making_items,
            ROUND(COALESCE(SUM(CASE WHEN f.order_profit < 0 THEN f.order_profit ELSE 0 END), 0), 2) AS total_loss_amount,
            COALESCE(SUM(f.is_canceled_or_fraud), 0) AS canceled_or_fraud_items
        FROM fact_order_items f
        JOIN dim_orders o ON f.order_id = o.order_id
        JOIN dim_customers c ON o.customer_id = c.customer_id
        JOIN dim_products p ON f.product_card_id = p.product_card_id
        WHERE {where_sql}
    """  # nosec B608 - only static column names & bound parameters enter where_sql

    order_loss_sql = f"""
        SELECT COUNT(*) AS loss_making_orders FROM (
            SELECT f.order_id
            FROM fact_order_items f
            JOIN dim_orders o ON f.order_id = o.order_id
            JOIN dim_customers c ON o.customer_id = c.customer_id
            JOIN dim_products p ON f.product_card_id = p.product_card_id
            WHERE {where_sql}
            GROUP BY f.order_id
            HAVING SUM(f.order_profit) < 0
        ) sub
    """  # nosec B608 - only static column names & bound parameters enter where_sql

    engine = get_engine(db_url)
    with engine.connect() as conn:
        row = conn.execute(text(sql), params).mappings().one()
        loss_orders = conn.execute(text(order_loss_sql), params).scalar_one()

    result = dict(row)
    result["loss_making_orders"] = int(loss_orders or 0)
    if len(_KPI_CACHE) > 256:
        _KPI_CACHE.clear()
    _KPI_CACHE[cache_key] = (now, dict(result))
    return result
