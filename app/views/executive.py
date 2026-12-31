"""Page 1: Executive Intelligence Dashboard with live cross-filtering."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from app.data_access import load_clean_orders, load_data_quality_report
from app.theme import (
    AMBER,
    CRIMSON,
    NAVY,
    PRIMARY,
    TEAL,
    render_kpi_card,
    render_page_header,
    style_fig,
)


def render() -> None:
    render_page_header(
        "Executive Intelligence Dashboard",
        "Real-time analytical overview of DataCo Smart Supply Chain performance, delivery reliability, and profitability.",
    )

    df = load_clean_orders()

    # Interactive filter bar
    with st.expander("Filters (all KPIs and charts update dynamically)", expanded=True):
        c1, c2, c3 = st.columns([1.3, 1, 1])
        min_d = df["order_date"].min().date()
        max_d = df["order_date"].max().date()
        date_range = c1.date_input("Order Date Range", value=(min_d, max_d), min_value=min_d, max_value=max_d)
        regions = c2.multiselect("Order Region", sorted(df["order_region"].dropna().unique().tolist()))
        modes = c3.multiselect("Shipping Mode", sorted(df["shipping_mode"].dropna().unique().tolist()))

        c4, c5, c6 = st.columns(3)
        cats = c4.multiselect("Product Category", sorted(df["category_name"].dropna().unique().tolist()))
        segs = c5.multiselect("Customer Segment", sorted(df["customer_segment"].dropna().unique().tolist()))
        dstats = c6.multiselect("Delivery Status", sorted(df["delivery_status"].dropna().unique().tolist()))

    # Apply filters
    fdf = df.copy()
    if isinstance(date_range, (list, tuple)) and len(date_range) == 2:
        start_ts = pd.Timestamp(date_range[0])
        end_ts = pd.Timestamp(date_range[1]) + pd.Timedelta(days=1) - pd.Timedelta(seconds=1)
        fdf = fdf[(fdf["order_date"] >= start_ts) & (fdf["order_date"] <= end_ts)]
    if regions:
        fdf = fdf[fdf["order_region"].isin(regions)]
    if modes:
        fdf = fdf[fdf["shipping_mode"].isin(modes)]
    if cats:
        fdf = fdf[fdf["category_name"].isin(cats)]
    if segs:
        fdf = fdf[fdf["customer_segment"].isin(segs)]
    if dstats:
        fdf = fdf[fdf["delivery_status"].isin(dstats)]

    if fdf.empty:
        st.warning("No orders match the selected filters. Adjust or clear filters to restore results.")
        return

    # Verified KPIs
    total_orders = int(fdf["order_id"].nunique())
    total_items = int(len(fdf))
    net_rev = float(fdf["net_sales"].sum())
    total_profit = float(fdf["order_profit"].sum())
    margin_pct = (total_profit / net_rev * 100.0) if net_rev > 0 else 0.0
    aov = (net_rev / total_orders) if total_orders > 0 else 0.0

    active = fdf[fdf["is_canceled_or_fraud"] == 0]
    active_late_pct = float(active["late_delivery_risk"].mean() * 100.0) if not active.empty else 0.0
    on_time_pct = (100.0 - active_late_pct) if not active.empty else 0.0
    avg_days = float(fdf["days_for_shipping_real"].mean())
    loss_orders = int((fdf.groupby("order_id")["order_profit"].sum() < 0).sum())

    # Row 1 KPIs
    k1, k2, k3, k4, k5 = st.columns(5)
    with k1:
        render_kpi_card("Total Orders", f"{total_orders:,}", f"{total_items:,} line items", "navy")
    with k2:
        render_kpi_card("Net Revenue", f"${net_rev/1e6:,.2f}M", f"Gross: ${fdf['gross_sales'].sum()/1e6:,.2f}M", "")
    with k3:
        render_kpi_card("Total Profit", f"${total_profit/1e6:,.2f}M", f"Margin: {margin_pct:.2f}%", "teal" if total_profit >= 0 else "crimson")
    with k4:
        render_kpi_card("Avg Order Value", f"${aov:,.2f}", "Net revenue / order", "navy")
    with k5:
        render_kpi_card("Loss-Making Orders", f"{loss_orders:,}", f"{loss_orders/max(total_orders,1)*100:.1f}% of orders", "crimson")

    st.markdown("<div style='height:10px;'></div>", unsafe_allow_html=True)

    # Row 2 KPIs
    k6, k7, k8, k9 = st.columns(4)
    with k6:
        render_kpi_card("On-Time Rate (Active)", f"{on_time_pct:.2f}%", "Excl. canceled & fraud", "teal")
    with k7:
        render_kpi_card("Late Rate (Active)", f"{active_late_pct:.2f}%", f"All-rows rate: {fdf['late_delivery_risk'].mean()*100:.2f}%", "amber")
    with k8:
        render_kpi_card("Avg Delivery Time", f"{avg_days:.2f} days", f"Scheduled avg: {fdf['days_for_shipment_scheduled'].mean():.2f} days", "")
    with k9:
        render_kpi_card("Canceled / Fraud Items", f"{int(fdf['is_canceled_or_fraud'].sum()):,}", f"{fdf['is_canceled_or_fraud'].mean()*100:.2f}% of line items", "amber")

    # Key analytical finding banner
    st.markdown(
        """
        <div class="nx-callout">
            <strong>Key Data Integrity & Structural Insight:</strong>
            Monthly volume drops sharply after <strong>Sep 2017</strong> (~5,200 → ~2,100 items/mo) due to a catalog assortment shift.
            Separately, <code>CANCELED</code> and <code>SUSPECTED_FRAUD</code> orders (7,754 items) carry <code>Late_delivery_risk = 0</code> in the raw CSV,
            so operational SLA metrics above report both the <strong>Active (non-canceled) Late Rate</strong> and the raw all-rows rate.
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Charts Row 1: Monthly Revenue & Profit Trend + Monthly Late Rate
    monthly = (
        fdf.groupby("order_year_month", as_index=False)
        .agg(
            net_revenue=("net_sales", "sum"),
            total_profit=("order_profit", "sum"),
            items=("order_item_id", "count"),
        )
        .sort_values("order_year_month")
    )
    m_active = (
        active.groupby("order_year_month", as_index=False)
        .agg(active_late_pct=("late_delivery_risk", lambda s: float(s.mean() * 100.0)))
    )
    monthly = monthly.merge(m_active, on="order_year_month", how="left")

    col_l, col_r = st.columns([1.4, 1])
    with col_l:
        fig_rev = go.Figure()
        fig_rev.add_bar(x=monthly["order_year_month"], y=monthly["net_revenue"], name="Net Revenue ($)", marker_color=PRIMARY, opacity=0.82)
        fig_rev.add_trace(
            go.Scatter(
                x=monthly["order_year_month"],
                y=monthly["total_profit"],
                name="Total Profit ($)",
                mode="lines+markers",
                yaxis="y2",
                line=dict(color=TEAL, width=2.5),
            )
        )
        fig_rev.update_layout(
            yaxis=dict(title="Net Revenue ($)"),
            yaxis2=dict(title="Total Profit ($)", overlaying="y", side="right", showgrid=False),
        )
        st.plotly_chart(style_fig(fig_rev, "Monthly Net Revenue & Profit Trend", 360), use_container_width=True)

    with col_r:
        fig_late = go.Figure()
        fig_late.add_trace(
            go.Scatter(
                x=monthly["order_year_month"],
                y=monthly["active_late_pct"],
                mode="lines+markers",
                name="Active Late Rate (%)",
                line=dict(color=AMBER, width=2.5),
            )
        )
        fig_late.update_layout(yaxis=dict(title="Late Delivery Rate (%)", range=[0, 100]))
        st.plotly_chart(style_fig(fig_late, "Monthly Active Late Delivery Rate (%)", 360), use_container_width=True)

    # Charts Row 2: Shipping Mode Performance + Delivery Status
    c_mode, c_status = st.columns([1.3, 1])
    with c_mode:
        mode_df = (
            fdf.groupby("shipping_mode", as_index=False)
            .agg(
                items=("order_item_id", "count"),
                actual_days=("days_for_shipping_real", "mean"),
                scheduled_days=("days_for_shipment_scheduled", "mean"),
            )
        )
        mode_act = active.groupby("shipping_mode", as_index=False).agg(
            active_late_pct=("late_delivery_risk", lambda s: float(s.mean() * 100.0))
        )
        mode_df = mode_df.merge(mode_act, on="shipping_mode", how="left").fillna(0)
        mode_df = mode_df.sort_values("active_late_pct", ascending=False)

        fig_mode = go.Figure()
        fig_mode.add_bar(
            x=mode_df["shipping_mode"],
            y=mode_df["active_late_pct"],
            name="Active Late Rate (%)",
            marker_color=[CRIMSON if v >= 75 else AMBER if v >= 45 else TEAL for v in mode_df["active_late_pct"]],
            text=[f"{v:.1f}%" for v in mode_df["active_late_pct"]],
            textposition="outside",
        )
        fig_mode.update_layout(yaxis=dict(title="Active Late Rate (%)", range=[0, 115]), hovermode="x")
        st.plotly_chart(style_fig(fig_mode, "Active Late Delivery Rate by Shipping Mode", 340), use_container_width=True)

    with c_status:
        st_df = fdf.groupby("delivery_status", as_index=False).agg(items=("order_item_id", "count"))
        fig_st = px.pie(
            st_df,
            names="delivery_status",
            values="items",
            hole=0.52,
            color="delivery_status",
            color_discrete_map={
                "Late delivery": CRIMSON,
                "Advance shipping": TEAL,
                "Shipping on time": PRIMARY,
                "Shipping canceled": "#94A3B8",
            },
        )
        fig_st.update_traces(textposition="inside", textinfo="percent+label")
        st.plotly_chart(style_fig(fig_st, "Delivery Status Distribution (All Items)", 340), use_container_width=True)

    # Charts Row 3: Regional Performance + Top Categories by Profit
    r_col, p_col = st.columns(2)
    with r_col:
        reg_df = (
            active.groupby("order_region", as_index=False)
            .agg(
                items=("order_item_id", "count"),
                late_pct=("late_delivery_risk", lambda s: float(s.mean() * 100.0)),
                net_rev=("net_sales", "sum"),
            )
            .sort_values("late_pct", ascending=True)
            .tail(12)
        )
        fig_reg = go.Figure(
            go.Bar(
                y=reg_df["order_region"],
                x=reg_df["late_pct"],
                orientation="h",
                marker_color=NAVY,
                text=[f"{v:.1f}%" for v in reg_df["late_pct"]],
                textposition="outside",
            )
        )
        fig_reg.update_layout(xaxis=dict(title="Active Late Rate (%)", range=[0, 80]), hovermode="y")
        st.plotly_chart(style_fig(fig_reg, "Top 12 Regions by Active Late Delivery Rate", 390), use_container_width=True)

    with p_col:
        cat_df = (
            fdf.groupby("category_name", as_index=False)
            .agg(net_revenue=("net_sales", "sum"), total_profit=("order_profit", "sum"))
            .sort_values("total_profit", ascending=False)
            .head(12)
            .sort_values("total_profit", ascending=True)
        )
        fig_cat = go.Figure(
            go.Bar(
                y=cat_df["category_name"],
                x=cat_df["total_profit"],
                orientation="h",
                marker_color=TEAL,
                text=[f"${v:,.0f}" for v in cat_df["total_profit"]],
                textposition="outside",
            )
        )
        fig_cat.update_layout(xaxis=dict(title="Total Profit ($)"), hovermode="y")
        st.plotly_chart(style_fig(fig_cat, "Top 12 Product Categories by Total Profit", 390), use_container_width=True)

    # Data quality summary expander
    dq = load_data_quality_report()
    if dq:
        with st.expander("Pipeline Data Quality & Audit Summary"):
            v = dq["validation"]
            st.write(
                f"**Rows:** {v['row_count']:,} | **Unique Orders:** {v['unique_order_ids']:,} | "
                f"**Full Duplicates:** {v['duplicate_full_rows']} | **Impossible Date Sequences:** {v['impossible_date_sequences']}"
            )
            st.write("**Documented Cleaning Actions:**")
            st.json(dq["cleaning_audit"])
