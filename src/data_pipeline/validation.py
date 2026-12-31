"""Schema, data quality, date-sequence, and categorical anomaly validation."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

import pandas as pd

from src.config import EXPECTED_RAW_COLUMNS
from src.logger import get_logger

logger = get_logger(__name__)


@dataclass
class ValidationReport:
    row_count: int
    column_count: int
    is_valid: bool
    missing_columns: list[str] = field(default_factory=list)
    extra_columns: list[str] = field(default_factory=list)
    duplicate_full_rows: int = 0
    duplicate_order_item_ids: int = 0
    unique_order_ids: int = 0
    unique_order_item_ids: int = 0
    null_counts: dict[str, int] = field(default_factory=dict)
    null_pct: dict[str, float] = field(default_factory=dict)
    invalid_order_dates: int = 0
    invalid_shipping_dates: int = 0
    impossible_date_sequences: int = 0
    order_date_min: str | None = None
    order_date_max: str | None = None
    shipping_date_min: str | None = None
    shipping_date_max: str | None = None
    numeric_state_anomalies: list[str] = field(default_factory=list)
    whitespace_issue_counts: dict[str, int] = field(default_factory=dict)
    category_id_name_mismatches: dict[str, list[int]] = field(default_factory=dict)
    financial_identity_checks: dict[str, float] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def validate_raw_dataset(df: pd.DataFrame) -> ValidationReport:
    """Validate raw DataCo schema, dates, duplicates, nulls, and anomalies."""
    if df is None or df.empty:
        return ValidationReport(
            row_count=0,
            column_count=0 if df is None else len(df.columns),
            is_valid=False,
            warnings=["Dataset is empty."],
        )

    actual_cols = set(df.columns)
    expected_cols = set(EXPECTED_RAW_COLUMNS)
    missing_cols = sorted(expected_cols - actual_cols)
    extra_cols = sorted(actual_cols - expected_cols)

    null_counts = {col: int(cnt) for col, cnt in df.isna().sum().items() if cnt > 0}
    null_pct = {col: round(cnt / len(df) * 100.0, 4) for col, cnt in null_counts.items()}

    dup_full = int(df.duplicated().sum())
    dup_item_id = int(df["Order Item Id"].duplicated().sum()) if "Order Item Id" in df.columns else 0
    unique_orders = int(df["Order Id"].nunique()) if "Order Id" in df.columns else 0
    unique_items = int(df["Order Item Id"].nunique()) if "Order Item Id" in df.columns else 0

    invalid_od = 0
    invalid_sd = 0
    impossible_seq = 0
    od_min = od_max = sd_min = sd_max = None
    if "order date (DateOrders)" in df.columns:
        od = pd.to_datetime(df["order date (DateOrders)"], errors="coerce")
        invalid_od = int(od.isna().sum())
        if od.notna().any():
            od_min = str(od.min())
            od_max = str(od.max())
    else:
        od = None

    if "shipping date (DateOrders)" in df.columns:
        sd = pd.to_datetime(df["shipping date (DateOrders)"], errors="coerce")
        invalid_sd = int(sd.isna().sum())
        if sd.notna().any():
            sd_min = str(sd.min())
            sd_max = str(sd.max())
    else:
        sd = None

    if od is not None and sd is not None:
        valid_mask = od.notna() & sd.notna()
        impossible_seq = int((sd[valid_mask] < od[valid_mask]).sum())

    # Categorical inconsistencies
    numeric_states: list[str] = []
    if "Customer State" in df.columns:
        numeric_states = sorted(
            str(v) for v in df["Customer State"].dropna().unique() if str(v).strip().isdigit()
        )

    whitespace_issues: dict[str, int] = {}
    for col in ["Product Name", "Category Name", "Order Region", "Department Name", "Order Country"]:
        if col in df.columns:
            s = df[col].dropna().astype(str)
            cnt = int(((s != s.str.strip()) | s.str.contains(r"\s{2,}", regex=True)).sum())
            if cnt > 0:
                whitespace_issues[col] = cnt

    cat_mismatch: dict[str, list[int]] = {}
    if {"Category Name", "Category Id"}.issubset(df.columns):
        grouped = df.assign(_cn=df["Category Name"].astype(str).str.strip()).groupby("_cn")["Category Id"].unique()
        for k, vals in grouped.items():
            if len(vals) > 1:
                cat_mismatch[str(k)] = sorted(int(v) for v in vals)

    # Financial identity checks
    fin_checks: dict[str, float] = {}
    if {"Benefit per order", "Order Profit Per Order"}.issubset(df.columns):
        fin_checks["max_diff_benefit_vs_profit"] = round(
            float((df["Benefit per order"] - df["Order Profit Per Order"]).abs().max()), 6
        )
    if {"Sales per customer", "Order Item Total"}.issubset(df.columns):
        fin_checks["max_diff_sales_per_cust_vs_total"] = round(
            float((df["Sales per customer"] - df["Order Item Total"]).abs().max()), 6
        )
    if {"Order Item Total", "Sales", "Order Item Discount"}.issubset(df.columns):
        fin_checks["max_diff_total_vs_sales_minus_disc"] = round(
            float((df["Order Item Total"] - (df["Sales"] - df["Order Item Discount"])).abs().max()), 6
        )
    if {"Sales", "Order Item Product Price", "Order Item Quantity"}.issubset(df.columns):
        fin_checks["max_diff_sales_vs_price_x_qty"] = round(
            float((df["Sales"] - (df["Order Item Product Price"] * df["Order Item Quantity"])).abs().max()), 6
        )

    warnings: list[str] = []
    if missing_cols:
        warnings.append(f"Missing expected columns: {missing_cols}")
    if dup_item_id > 0:
        warnings.append(f"Found {dup_item_id} duplicate Order Item Id rows.")
    if invalid_od > 0 or invalid_sd > 0:
        warnings.append(f"Unparseable dates: order={invalid_od}, shipping={invalid_sd}.")
    if impossible_seq > 0:
        warnings.append(f"Found {impossible_seq} rows where shipping date precedes order date.")
    if numeric_states:
        warnings.append(f"Numeric values in Customer State: {numeric_states}")
    if cat_mismatch:
        warnings.append(f"Category Name -> multiple Category Id mappings: {cat_mismatch}")

    is_valid = len(missing_cols) == 0 and dup_item_id == 0 and len(df) > 0

    report = ValidationReport(
        row_count=len(df),
        column_count=len(df.columns),
        is_valid=is_valid,
        missing_columns=missing_cols,
        extra_columns=extra_cols,
        duplicate_full_rows=dup_full,
        duplicate_order_item_ids=dup_item_id,
        unique_order_ids=unique_orders,
        unique_order_item_ids=unique_items,
        null_counts=null_counts,
        null_pct=null_pct,
        invalid_order_dates=invalid_od,
        invalid_shipping_dates=invalid_sd,
        impossible_date_sequences=impossible_seq,
        order_date_min=od_min,
        order_date_max=od_max,
        shipping_date_min=sd_min,
        shipping_date_max=sd_max,
        numeric_state_anomalies=numeric_states,
        whitespace_issue_counts=whitespace_issues,
        category_id_name_mismatches=cat_mismatch,
        financial_identity_checks=fin_checks,
        warnings=warnings,
    )
    logger.info(
        "Validation complete | valid=%s | rows=%d | dup_full=%d | impossible_dates=%d | warnings=%d",
        report.is_valid,
        report.row_count,
        report.duplicate_full_rows,
        report.impossible_date_sequences,
        len(report.warnings),
    )
    return report
