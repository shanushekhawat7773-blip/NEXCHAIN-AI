"""Reusable cleaning and transformation functions (raw -> cleaned layer)."""

from __future__ import annotations

import re
from typing import Any

import numpy as np
import pandas as pd

from src.config import DROPPED_RAW_COLUMNS
from src.country_map import map_country_to_en_iso3
from src.logger import get_logger

logger = get_logger(__name__)

RAW_TO_CLEAN_MAP: dict[str, str] = {
    "Order Item Id": "order_item_id",
    "Order Id": "order_id",
    "Customer Id": "customer_id",
    "order date (DateOrders)": "order_date",
    "shipping date (DateOrders)": "shipping_date",
    "Type": "payment_type",
    "Shipping Mode": "shipping_mode",
    "Days for shipping (real)": "days_for_shipping_real",
    "Days for shipment (scheduled)": "days_for_shipment_scheduled",
    "Delivery Status": "delivery_status",
    "Order Status": "order_status",
    "Late_delivery_risk": "late_delivery_risk",
    "Category Id": "category_id",
    "Category Name": "category_name",
    "Department Id": "department_id",
    "Department Name": "department_name",
    "Product Card Id": "product_card_id",
    "Product Name": "product_name",
    "Product Image": "product_image",
    "Order Item Product Price": "unit_price",
    "Order Item Quantity": "quantity",
    "Sales": "gross_sales",
    "Order Item Discount": "discount_amount",
    "Order Item Discount Rate": "discount_rate",
    "Order Item Total": "net_sales",
    "Order Profit Per Order": "order_profit",
    "Order Item Profit Ratio": "profit_ratio",
    "Customer Segment": "customer_segment",
    "Customer Fname": "customer_fname",
    "Customer Lname": "customer_lname",
    "Customer City": "customer_city",
    "Customer State": "customer_state",
    "Customer Country": "customer_country_raw",
    "Customer Street": "customer_street",
    "Customer Zipcode": "customer_zipcode",
    "Latitude": "customer_latitude",
    "Longitude": "customer_longitude",
    "Market": "market",
    "Order Region": "order_region",
    "Order Country": "order_country_raw",
    "Order State": "order_state",
    "Order City": "order_city",
    "Order Zipcode": "order_zipcode",
}

_MULTI_WS_RE = re.compile(r"\s+")


def normalize_whitespace(series: pd.Series) -> pd.Series:
    """Strip leading/trailing spaces and collapse repeated internal spaces."""
    return (
        series.astype("string")
        .str.strip()
        .str.replace(_MULTI_WS_RE, " ", regex=True)
    )


def clean_dataset(raw_df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Transform raw DataCo dataframe into a validated, analysis-ready dataframe.

    Returns
    -------
    clean_df : pd.DataFrame
        Cleaned line-item dataframe with snake_case columns and derived analytics fields.
    audit_log : dict
        Documented record of every cleaning decision and count of affected rows.
    """
    if raw_df is None or raw_df.empty:
        raise ValueError("Cannot clean an empty dataframe.")

    audit: dict[str, Any] = {
        "input_rows": int(len(raw_df)),
        "dropped_columns": {},
        "imputed_or_flagged": {},
        "anomalies_handled": {},
    }

    df = raw_df.copy()

    # 1. Drop documented useless/duplicate columns
    cols_to_drop = [c for c in DROPPED_RAW_COLUMNS if c in df.columns]
    for c in cols_to_drop:
        audit["dropped_columns"][c] = DROPPED_RAW_COLUMNS[c]
    df = df.drop(columns=cols_to_drop)

    # 2. Rename to consistent snake_case
    rename_subset = {k: v for k, v in RAW_TO_CLEAN_MAP.items() if k in df.columns}
    df = df.rename(columns=rename_subset)

    # 3. Remove exact duplicate rows & duplicate order_item_id
    before_dedup = len(df)
    df = df.drop_duplicates()
    if "order_item_id" in df.columns:
        df = df.drop_duplicates(subset=["order_item_id"], keep="first")
    audit["anomalies_handled"]["duplicates_removed"] = int(before_dedup - len(df))

    # 4. Parse dates & filter impossible dates (record count, never silently drop)
    df["order_date"] = pd.to_datetime(df["order_date"], errors="coerce")
    df["shipping_date"] = pd.to_datetime(df["shipping_date"], errors="coerce")

    bad_dates = int((df["order_date"].isna() | df["shipping_date"].isna()).sum())
    audit["anomalies_handled"]["invalid_dates_removed"] = bad_dates
    if bad_dates > 0:
        df = df[df["order_date"].notna() & df["shipping_date"].notna()].copy()

    impossible_seq = int((df["shipping_date"] < df["order_date"]).sum())
    audit["anomalies_handled"]["impossible_date_sequences_flagged"] = impossible_seq
    df["has_impossible_date_seq"] = (df["shipping_date"] < df["order_date"]).astype(int)

    # 5. String whitespace normalization across categorical & text columns
    str_cols = [
        "payment_type",
        "shipping_mode",
        "delivery_status",
        "order_status",
        "category_name",
        "department_name",
        "product_name",
        "customer_segment",
        "customer_fname",
        "customer_lname",
        "customer_city",
        "customer_state",
        "customer_country_raw",
        "customer_street",
        "market",
        "order_region",
        "order_country_raw",
        "order_state",
        "order_city",
    ]
    for col in str_cols:
        if col in df.columns:
            df[col] = normalize_whitespace(df[col])

    # 6. Documented missing value handling
    if "customer_lname" in df.columns:
        n_miss = int(df["customer_lname"].isna().sum())
        df["customer_lname"] = df["customer_lname"].fillna("Unknown")
        audit["imputed_or_flagged"]["customer_lname_filled_unknown"] = n_miss

    if "customer_zipcode" in df.columns:
        n_miss = int(df["customer_zipcode"].isna().sum())
        df["customer_zipcode"] = (
            df["customer_zipcode"]
            .apply(lambda x: f"{int(x):05d}" if pd.notna(x) else "Unknown")
        )
        audit["imputed_or_flagged"]["customer_zipcode_filled_unknown"] = n_miss

    if "order_zipcode" in df.columns:
        n_miss = int(df["order_zipcode"].isna().sum())
        df["order_zipcode_missing"] = df["order_zipcode"].isna().astype(int)
        df["order_zipcode"] = (
            df["order_zipcode"]
            .apply(lambda x: f"{int(x):05d}" if pd.notna(x) else "Unknown")
        )
        audit["imputed_or_flagged"]["order_zipcode_filled_unknown_and_flagged"] = n_miss

    # 7. Flag numeric Customer State anomalies (e.g., zip codes '95758', '91732' entered in state field)
    if "customer_state" in df.columns:
        numeric_mask = df["customer_state"].fillna("").str.isdigit()
        audit["anomalies_handled"]["numeric_customer_state_flagged"] = int(numeric_mask.sum())
        df["customer_state_clean"] = np.where(numeric_mask, "CA (zip-entry)", df["customer_state"])

    # 8. Normalize country names (Spanish -> English + ISO-3) without inventing coordinates
    order_country_unique = df["order_country_raw"].dropna().unique()
    oc_en_map = {c: map_country_to_en_iso3(str(c))[0] for c in order_country_unique}
    oc_iso_map = {c: map_country_to_en_iso3(str(c))[1] for c in order_country_unique}
    df["order_country"] = df["order_country_raw"].map(oc_en_map).fillna("Unknown")
    df["order_country_iso3"] = df["order_country_raw"].map(oc_iso_map)

    cust_country_unique = df["customer_country_raw"].dropna().unique()
    cc_en_map = {c: map_country_to_en_iso3(str(c))[0] for c in cust_country_unique}
    df["customer_country"] = df["customer_country_raw"].map(cc_en_map).fillna("Unknown")

    unmapped_iso = sorted(df.loc[df["order_country_iso3"].isna(), "order_country"].unique().tolist())
    audit["anomalies_handled"]["unmapped_country_iso3"] = unmapped_iso

    # 9. Canonical customer display name (privacy-safe: initials only in UI if needed)
    df["customer_full_name"] = (
        df["customer_fname"].fillna("Unknown").astype(str)
        + " "
        + df["customer_lname"].fillna("Unknown").astype(str)
    ).str.strip()

    # 10. Numeric type enforcement & derived analytical columns
    int_cols = [
        "order_item_id",
        "order_id",
        "customer_id",
        "days_for_shipping_real",
        "days_for_shipment_scheduled",
        "late_delivery_risk",
        "category_id",
        "department_id",
        "product_card_id",
        "quantity",
    ]
    for col in int_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").astype("Int64")

    float_cols = [
        "unit_price",
        "gross_sales",
        "discount_amount",
        "discount_rate",
        "net_sales",
        "order_profit",
        "profit_ratio",
        "customer_latitude",
        "customer_longitude",
    ]
    for col in float_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").astype("float64")

    # Derived delivery & fulfillment flags
    df["shipping_delay_days"] = (
        df["days_for_shipping_real"] - df["days_for_shipment_scheduled"]
    ).astype("Int64")
    df["is_canceled_or_fraud"] = df["order_status"].isin(["CANCELED", "SUSPECTED_FRAUD"]).astype(int)
    df["is_loss_making"] = (df["order_profit"] < 0).astype(int)
    df["is_low_margin"] = (
        (df["net_sales"] > 0) & ((df["order_profit"] / df["net_sales"]) >= 0) & ((df["order_profit"] / df["net_sales"]) < 0.05)
    ).astype(int)
    df["computed_profit_margin"] = np.where(
        df["net_sales"] > 0, df["order_profit"] / df["net_sales"], np.nan
    )
    df["implied_cost"] = df["net_sales"] - df["order_profit"]

    # Order-time calendar features (safe at order placement time)
    df["order_year"] = df["order_date"].dt.year
    df["order_month"] = df["order_date"].dt.month
    df["order_year_month"] = df["order_date"].dt.to_period("M").astype(str)
    df["order_quarter"] = df["order_date"].dt.quarter
    df["order_day_of_week"] = df["order_date"].dt.day_of_week
    df["order_hour"] = df["order_date"].dt.hour
    df["is_weekend"] = (df["order_day_of_week"] >= 5).astype(int)

    # Convert nullable pandas string dtype to standard Python object/str for broad SQL/Arrow compat
    for col in df.columns:
        if isinstance(df[col].dtype, pd.StringDtype):
            df[col] = df[col].astype(object)

    # Deterministic ordering
    df = df.sort_values(["order_date", "order_id", "order_item_id"]).reset_index(drop=True)

    audit["output_rows"] = int(len(df))
    audit["output_columns"] = int(len(df.columns))
    audit["unique_orders"] = int(df["order_id"].nunique())
    audit["canceled_or_fraud_rows"] = int(df["is_canceled_or_fraud"].sum())
    audit["loss_making_rows"] = int(df["is_loss_making"].sum())

    logger.info(
        "Cleaning complete | output_rows=%d | cols=%d | unique_orders=%d | unmapped_iso3=%d",
        audit["output_rows"],
        audit["output_columns"],
        audit["unique_orders"],
        len(unmapped_iso),
    )
    return df, audit
