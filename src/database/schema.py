"""Normalized relational schema DDL helpers (SQLite & PostgreSQL compatible)."""

from __future__ import annotations

from sqlalchemy import Engine, text

INDEX_STATEMENTS = [
    "CREATE INDEX IF NOT EXISTS idx_fact_order_date ON fact_order_items(order_date)",
    "CREATE INDEX IF NOT EXISTS idx_fact_ym ON fact_order_items(order_year_month)",
    "CREATE INDEX IF NOT EXISTS idx_fact_order_id ON fact_order_items(order_id)",
    "CREATE INDEX IF NOT EXISTS idx_fact_product ON fact_order_items(product_card_id)",
    "CREATE INDEX IF NOT EXISTS idx_orders_region ON dim_orders(order_region)",
    "CREATE INDEX IF NOT EXISTS idx_orders_shipping ON dim_orders(shipping_mode)",
    "CREATE INDEX IF NOT EXISTS idx_orders_customer ON dim_orders(customer_id)",
    "CREATE INDEX IF NOT EXISTS idx_orders_status ON dim_orders(delivery_status)",
]


def create_indexes(engine: Engine) -> None:
    """Create analytical query indexes safely across SQLite and PostgreSQL."""
    with engine.begin() as conn:
        for stmt in INDEX_STATEMENTS:
            conn.execute(text(stmt))
