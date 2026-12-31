"""Independent KPI parity verification: Pandas (Parquet) vs. SQLite analytical layer."""

from __future__ import annotations

import pandas as pd
import pytest

from src.config import settings
from src.database.queries import query_kpis_filtered, query_view


def test_full_dataset_pandas_vs_sql_kpi_parity() -> None:
    parquet_path = settings.processed_dir / "orders_clean.parquet"
    if not parquet_path.exists():
        pytest.skip("Processed dataset missing.")

    df = pd.read_parquet(parquet_path)
    sql_kpis = query_kpis_filtered()

    active = df[df["is_canceled_or_fraud"] == 0]
    pd_orders = int(df["order_id"].nunique())
    pd_items = int(len(df))
    pd_gross = round(float(df["gross_sales"].sum()), 2)
    pd_net = round(float(df["net_sales"].sum()), 2)
    pd_disc = round(float(df["discount_amount"].sum()), 2)
    pd_profit = round(float(df["order_profit"].sum()), 2)
    pd_margin = round(pd_profit / pd_net * 100.0, 2)
    pd_aov = round(pd_net / pd_orders, 2)
    pd_late_all = round(float(df["late_delivery_risk"].mean() * 100.0), 2)
    pd_late_active = round(float(active["late_delivery_risk"].mean() * 100.0), 2)
    pd_ontime_active = round(float((active["late_delivery_risk"] == 0).mean() * 100.0), 2)
    pd_loss_items = int(df["is_loss_making"].sum())
    pd_loss_orders = int((df.groupby("order_id")["order_profit"].sum() < 0).sum())
    pd_loss_amt = round(float(df.loc[df["order_profit"] < 0, "order_profit"].sum()), 2)

    assert sql_kpis["total_orders"] == pd_orders
    assert sql_kpis["total_order_items"] == pd_items
    assert sql_kpis["gross_sales"] == pytest.approx(pd_gross, abs=0.05)
    assert sql_kpis["total_revenue"] == pytest.approx(pd_net, abs=0.05)
    assert sql_kpis["total_discount"] == pytest.approx(pd_disc, abs=0.05)
    assert sql_kpis["total_profit"] == pytest.approx(pd_profit, abs=0.05)
    assert sql_kpis["profit_margin_pct"] == pytest.approx(pd_margin, abs=0.02)
    assert sql_kpis["avg_order_value"] == pytest.approx(pd_aov, abs=0.02)
    assert sql_kpis["late_delivery_rate_pct"] == pytest.approx(pd_late_all, abs=0.02)
    assert sql_kpis["active_late_rate_pct"] == pytest.approx(pd_late_active, abs=0.02)
    assert sql_kpis["on_time_delivery_rate_pct"] == pytest.approx(pd_ontime_active, abs=0.02)
    assert sql_kpis["loss_making_items"] == pd_loss_items
    assert sql_kpis["loss_making_orders"] == pd_loss_orders
    assert sql_kpis["total_loss_amount"] == pytest.approx(pd_loss_amt, abs=0.05)

    # Verify shipping mode SQL view sums match total items
    mode_view = query_view("vw_shipping_mode_comparison")
    assert int(mode_view["order_items"].sum()) == pd_items
    assert round(float(mode_view["net_revenue"].sum()), 2) == pytest.approx(pd_net, abs=1.0)

    # Verify delivery status view shares sum to ~100%
    ds_view = query_view("vw_late_delivery_rate")
    assert int(ds_view["order_items"].sum()) == pd_items
    assert round(float(ds_view["share_pct"].sum()), 1) == pytest.approx(100.0, abs=0.2)
