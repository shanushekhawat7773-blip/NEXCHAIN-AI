"""REST API routes for NEXCHAIN AI with constant-time auth and strict input validation."""

from __future__ import annotations

import hmac
import json
import re
from functools import lru_cache
from typing import Any

import pandas as pd
from fastapi import APIRouter, Depends, Header, HTTPException, Query

from api.schemas import (
    CopilotRequest,
    CopilotResponse,
    ModeCompareItem,
    ModeCompareResponse,
    PredictionRequest,
    PredictionResponse,
)
from src.analytics.copilot import answer_supply_chain_question
from src.analytics.profitability import compute_profitability_analysis
from src.analytics.recommendations import generate_recommendations
from src.analytics.regional import compute_regional_intelligence
from src.config import settings
from src.database.queries import (
    ALLOWED_VIEWS,
    query_kpis_filtered,
    query_view_paginated,
)
from src.logger import get_logger
from src.ml.predict import SHIPPING_MODE_SCHEDULED_DAYS, predict_delivery_risk

logger = get_logger(__name__)
router = APIRouter(prefix="/api/v1", tags=["NEXCHAIN AI"])

_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def verify_api_key(x_api_key: str | None = Header(default=None)) -> None:
    """Enforce constant-time API key check when NEXCHAIN_API_KEY is configured."""
    if not settings.api_key:
        return
    if not x_api_key or not hmac.compare_digest(x_api_key, settings.api_key):
        raise HTTPException(status_code=401, detail="Invalid or missing X-API-Key header.")


def _validate_iso_date(val: str | None, param_name: str) -> str | None:
    if val is None:
        return None
    if not _ISO_DATE_RE.match(val):
        raise HTTPException(
            status_code=422,
            detail=f"Invalid {param_name} format. Expected YYYY-MM-DD.",
        )
    if pd.isna(pd.to_datetime(val, format="%Y-%m-%d", errors="coerce")):
        raise HTTPException(status_code=422, detail=f"Invalid calendar date for {param_name}.")
    return val


@lru_cache(maxsize=1)
def _load_clean_df_cached() -> pd.DataFrame:
    parquet_path = settings.processed_dir / "orders_clean.parquet"
    if not parquet_path.exists():
        raise FileNotFoundError("Cleaned dataset not found. Run ETL pipeline first.")
    return pd.read_parquet(parquet_path)


def _read_json_artifact(filename: str) -> dict[str, Any]:
    path = settings.model_artifacts_dir / filename
    if not path.exists():
        raise HTTPException(
            status_code=404,
            detail=f"Artifact '{filename}' not found. Run training/forecasting scripts first.",
        )
    return json.loads(path.read_text(encoding="utf-8"))


@router.get("/kpis")
def get_kpis(
    date_start: str | None = Query(default=None, description="YYYY-MM-DD"),
    date_end: str | None = Query(default=None, description="YYYY-MM-DD"),
    region: list[str] | None = Query(default=None),
    shipping_mode: list[str] | None = Query(default=None),
    category: list[str] | None = Query(default=None),
    segment: list[str] | None = Query(default=None),
    delivery_status: list[str] | None = Query(default=None),
    _: None = Depends(verify_api_key),
) -> dict[str, Any]:
    ds = _validate_iso_date(date_start, "date_start")
    de = _validate_iso_date(date_end, "date_end")
    if ds and de and ds > de:
        raise HTTPException(status_code=422, detail="date_start must not be after date_end.")
    try:
        return query_kpis_filtered(
            date_start=ds,
            date_end=de,
            regions=region,
            shipping_modes=shipping_mode,
            categories=category,
            segments=segment,
            delivery_statuses=delivery_status,
        )
    except Exception as exc:
        logger.error("KPI query failed: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to compute KPIs from database.") from None


@router.get("/views/{view_name}")
def get_analytical_view(
    view_name: str,
    limit: int = Query(default=100, ge=1, le=5000),
    offset: int = Query(default=0, ge=0, le=500000),
    _: None = Depends(verify_api_key),
) -> dict[str, Any]:
    if view_name not in ALLOWED_VIEWS:
        raise HTTPException(
            status_code=400,
            detail=f"View '{view_name}' is not allowed. Choose from: {sorted(ALLOWED_VIEWS)}",
        )
    try:
        total, df = query_view_paginated(view_name, limit=limit, offset=offset)
        return {
            "view": view_name,
            "total_rows": total,
            "limit": limit,
            "offset": offset,
            "rows": df.where(pd.notna(df), None).to_dict(orient="records"),
        }
    except Exception as exc:
        logger.error("View query failed (%s): %s", view_name, exc)
        raise HTTPException(status_code=500, detail="Database view query failed.") from None


@router.get("/models/metadata")
def get_model_metadata(_: None = Depends(verify_api_key)) -> dict[str, Any]:
    return _read_json_artifact("model_metadata.json")


@router.get("/models/shap")
def get_global_shap(_: None = Depends(verify_api_key)) -> dict[str, Any]:
    return _read_json_artifact("shap_global.json")


@router.post("/predict", response_model=PredictionResponse)
def predict_order_risk(
    request: PredictionRequest,
    _: None = Depends(verify_api_key),
) -> PredictionResponse:
    try:
        payload = request.model_dump()
        parsed_dt = pd.to_datetime(payload["order_date"], errors="coerce")
        if pd.isna(parsed_dt):
            raise HTTPException(status_code=422, detail="Invalid order_date format. Use YYYY-MM-DD HH:MM:SS.")
        result = predict_delivery_risk(payload)
        return PredictionResponse(**result)
    except HTTPException:
        raise
    except FileNotFoundError as exc:
        logger.warning("Prediction artifact missing: %s", exc)
        raise HTTPException(status_code=503, detail="Prediction model artifact is unavailable.") from None
    except RuntimeError as exc:
        logger.error("Prediction integrity/runtime error: %s", exc)
        raise HTTPException(status_code=503, detail="Prediction model failed integrity verification.") from None
    except Exception as exc:
        logger.error("Prediction error: %s", exc)
        raise HTTPException(status_code=500, detail="Prediction service encountered an error.") from None


@router.get("/forecast")
def get_forecast_results(
    category: str | None = Query(default=None, max_length=80, description="Optional eligible category name"),
    _: None = Depends(verify_api_key),
) -> dict[str, Any]:
    data = _read_json_artifact("forecast_artifacts.json")
    if category:
        cat_fc = data.get("category_forecasts", {}).get(category)
        if not cat_fc:
            raise HTTPException(
                status_code=404,
                detail=(
                    f"Forecast unavailable for '{category}'. Categories with <24 months history "
                    "are excluded to avoid unreliable extrapolation."
                ),
            )
        return {"category": category, "forecast": cat_fc}
    return data


@router.get("/recommendations")
def get_recommendations(_: None = Depends(verify_api_key)) -> dict[str, Any]:
    try:
        return _cached_recommendations_json()
    except FileNotFoundError as exc:
        logger.warning("Recommendations data missing: %s", exc)
        raise HTTPException(status_code=503, detail="Analytical dataset is unavailable.") from None
    except Exception as exc:
        logger.error("Recommendations error: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to generate recommendations.") from None


@router.post("/copilot/ask", response_model=CopilotResponse)
def ask_copilot(
    request: CopilotRequest,
    _: None = Depends(verify_api_key),
) -> CopilotResponse:
    try:
        res = answer_supply_chain_question(request.question)
        return CopilotResponse(**res)
    except Exception as exc:
        logger.error("Copilot error: %s", exc)
        raise HTTPException(status_code=500, detail="Copilot encountered an error while querying analytics.") from None


def _df_to_records_clean(df: pd.DataFrame, max_rows: int | None = None) -> list[dict[str, Any]]:
    sub = df.head(max_rows) if max_rows is not None else df
    out = sub.copy()
    for col in out.columns:
        if pd.api.types.is_datetime64_any_dtype(out[col]):
            out[col] = out[col].dt.strftime("%Y-%m-%d")
        elif isinstance(out[col].dtype, pd.CategoricalDtype):
            out[col] = out[col].astype(str)
    return out.where(pd.notna(out), None).to_dict(orient="records")


@lru_cache(maxsize=1)
def _cached_profitability_json() -> dict[str, Any]:
    raw = compute_profitability_analysis(_load_clean_df_cached())
    if raw.get("empty"):
        return {"empty": True}
    return {
        "empty": False,
        "summary": raw["summary"],
        "leakage_score_formula": raw["leakage_score_formula"],
        "category_profitability": _df_to_records_clean(raw["category_profitability"], 25),
        "product_profitability": _df_to_records_clean(raw["product_profitability"], 60),
        "discount_impact": _df_to_records_clean(raw["discount_impact"]),
        "region_profitability": _df_to_records_clean(raw["region_profitability"]),
        "shipping_mode_profitability": _df_to_records_clean(raw["shipping_mode_profitability"]),
        "statistical_tests": raw["statistical_tests"],
        "scenarios": raw["scenarios"],
        "top_loss_orders": _df_to_records_clean(raw["top_loss_orders"], 20),
    }


@lru_cache(maxsize=1)
def _cached_regional_json() -> dict[str, Any]:
    raw = compute_regional_intelligence(_load_clean_df_cached())
    if raw.get("empty"):
        return {"empty": True}
    return {
        "empty": False,
        "market_summary": _df_to_records_clean(raw["market_summary"]),
        "region_summary": _df_to_records_clean(raw["region_summary"]),
        "country_summary": _df_to_records_clean(raw["country_summary"], 40),
        "shipping_mode_mix": _df_to_records_clean(raw["shipping_mode_mix"]),
        "underperforming_regions": _df_to_records_clean(raw["underperforming_regions"]),
        "thresholds": raw["thresholds"],
        "geographic_caveat": raw["geographic_caveat"],
    }


@lru_cache(maxsize=1)
def _cached_recommendations_json() -> dict[str, Any]:
    df = _load_clean_df_cached()
    fc = None
    mm = None
    fc_path = settings.model_artifacts_dir / "forecast_artifacts.json"
    mm_path = settings.model_artifacts_dir / "model_metadata.json"
    if fc_path.exists():
        fc = json.loads(fc_path.read_text(encoding="utf-8"))
    if mm_path.exists():
        mm = json.loads(mm_path.read_text(encoding="utf-8"))
    recs = generate_recommendations(df, forecast_artifacts=fc, model_metadata=mm)
    return {"count": len(recs), "recommendations": recs}


@router.get("/analytics/profitability")
def get_profitability(_: None = Depends(verify_api_key)) -> dict[str, Any]:
    try:
        return _cached_profitability_json()
    except FileNotFoundError as exc:
        logger.warning("Profitability data missing: %s", exc)
        raise HTTPException(status_code=503, detail="Analytical dataset is unavailable.") from None
    except Exception as exc:
        logger.error("Profitability error: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to compute profitability analytics.") from None


@router.get("/analytics/regional")
def get_regional(_: None = Depends(verify_api_key)) -> dict[str, Any]:
    try:
        return _cached_regional_json()
    except FileNotFoundError as exc:
        logger.warning("Regional data missing: %s", exc)
        raise HTTPException(status_code=503, detail="Analytical dataset is unavailable.") from None
    except Exception as exc:
        logger.error("Regional error: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to compute regional analytics.") from None


@router.get("/analytics/filter-options")
def get_filter_options(_: None = Depends(verify_api_key)) -> dict[str, Any]:
    try:
        df = _load_clean_df_cached()
        return {
            "regions": sorted(df["order_region"].dropna().astype(str).unique().tolist()),
            "shipping_modes": sorted(df["shipping_mode"].dropna().astype(str).unique().tolist()),
            "categories": sorted(df["category_name"].dropna().astype(str).unique().tolist()),
            "segments": sorted(df["customer_segment"].dropna().astype(str).unique().tolist()),
            "delivery_statuses": sorted(df["delivery_status"].dropna().astype(str).unique().tolist()),
            "date_min": str(pd.to_datetime(df["order_date"]).min().date()),
            "date_max": str(pd.to_datetime(df["order_date"]).max().date()),
        }
    except FileNotFoundError:
        raise HTTPException(status_code=503, detail="Analytical dataset is unavailable.") from None


@router.post("/predict/compare-modes", response_model=ModeCompareResponse)
def compare_shipping_modes(
    request: PredictionRequest,
    _: None = Depends(verify_api_key),
) -> ModeCompareResponse:
    """What-if SLA simulator: score identical order across all 4 shipping tiers."""
    base_payload = request.model_dump()
    parsed_dt = pd.to_datetime(base_payload["order_date"], errors="coerce")
    if pd.isna(parsed_dt):
        raise HTTPException(status_code=422, detail="Invalid order_date format. Use YYYY-MM-DD HH:MM:SS.")

    modes = ["Same Day", "First Class", "Second Class", "Standard Class"]
    items: list[ModeCompareItem] = []
    model_used = "unknown"
    try:
        for mode in modes:
            p = dict(base_payload)
            p["shipping_mode"] = mode
            p["days_for_shipment_scheduled"] = SHIPPING_MODE_SCHEDULED_DAYS[mode]
            res = predict_delivery_risk(p)
            model_used = res["model_used"]
            items.append(
                ModeCompareItem(
                    shipping_mode=mode,  # type: ignore[arg-type]
                    scheduled_days=SHIPPING_MODE_SCHEDULED_DAYS[mode],
                    late_delivery_probability_pct=res["late_delivery_probability_pct"],
                    risk_classification=res["risk_classification"],
                    risk_tier=res["risk_tier"],
                )
            )
        items.sort(key=lambda x: x.late_delivery_probability_pct)
        best = items[0]
        worst = items[-1]
        return ModeCompareResponse(
            recommended_mode=best.shipping_mode,
            max_risk_reduction_pct=round(worst.late_delivery_probability_pct - best.late_delivery_probability_pct, 2),
            model_used=model_used,
            comparisons=items,
            disclaimer=(
                "Counterfactual comparison holds order attributes constant and varies shipping SLA tier only. "
                "Historical estimates are not guaranteed delivery outcomes."
            ),
        )
    except FileNotFoundError:
        raise HTTPException(status_code=503, detail="Prediction model artifact is unavailable.") from None
    except RuntimeError:
        raise HTTPException(status_code=503, detail="Prediction model failed integrity verification.") from None
    except Exception as exc:
        logger.error("Mode comparison error: %s", exc)
        raise HTTPException(status_code=500, detail="Shipping mode comparison failed.") from None


@lru_cache(maxsize=1)
def _cached_orders_ledger() -> pd.DataFrame:
    """Pre-aggregate order-level P&L once in RAM for sub-15ms search/sort/pagination."""
    df = _load_clean_df_cached()
    orders = (
        df.groupby("order_id", as_index=False)
        .agg(
            order_date=("order_date", "min"),
            market=("market", "first"),
            order_region=("order_region", "first"),
            order_country=("order_country", "first"),
            shipping_mode=("shipping_mode", "first"),
            delivery_status=("delivery_status", "first"),
            customer_segment=("customer_segment", "first"),
            item_count=("order_item_id", "count"),
            net_revenue=("net_sales", "sum"),
            order_profit=("order_profit", "sum"),
            has_late_item=("late_delivery_risk", "max"),
        )
    )
    orders["order_date"] = pd.to_datetime(orders["order_date"]).dt.strftime("%Y-%m-%d %H:%M:%S")
    orders["net_revenue"] = orders["net_revenue"].round(2)
    orders["order_profit"] = orders["order_profit"].round(2)
    orders["profit_margin_pct"] = (
        (orders["order_profit"] / orders["net_revenue"].replace(0, float("nan"))) * 100.0
    ).fillna(0.0).round(2)
    orders["is_loss_making_order"] = (orders["order_profit"] < 0).astype(int)
    orders["_search_blob"] = (
        orders["order_id"].astype(str)
        + " "
        + orders["order_region"].fillna("").astype(str)
        + " "
        + orders["order_country"].fillna("").astype(str)
        + " "
        + orders["customer_segment"].fillna("").astype(str)
    ).str.lower()
    return orders


_ORDER_SORT_SPECS: dict[str, tuple[str, bool]] = {
    "profit_asc": ("order_profit", True),
    "profit_desc": ("order_profit", False),
    "revenue_desc": ("net_revenue", False),
    "date_desc": ("order_date", False),
    "margin_asc": ("profit_margin_pct", True),
}


@router.get("/orders/explorer")
def explore_orders(
    search: str | None = Query(default=None, max_length=64),
    shipping_mode: str | None = Query(default=None, max_length=40),
    loss_only: bool = Query(default=False),
    late_only: bool = Query(default=False),
    sort: str = Query(default="profit_asc"),
    limit: int = Query(default=25, ge=1, le=200),
    offset: int = Query(default=0, ge=0, le=500000),
    _: None = Depends(verify_api_key),
) -> dict[str, Any]:
    """Sub-15ms safe search, filter, sort & pagination over 65,752 order-level P&L records."""
    sort_col, sort_asc = _ORDER_SORT_SPECS.get(sort, ("order_profit", True))
    try:
        orders = _cached_orders_ledger()
        mask = pd.Series(True, index=orders.index)
        if search and search.strip():
            # Literal substring search (regex=False prevents ReDoS!)
            mask &= orders["_search_blob"].str.contains(search.strip().lower(), regex=False)
        if shipping_mode and shipping_mode.strip():
            mask &= orders["shipping_mode"] == shipping_mode.strip()
        if loss_only:
            mask &= orders["is_loss_making_order"] == 1
        if late_only:
            mask &= orders["has_late_item"] == 1

        filtered = orders.loc[mask]
        total = int(len(filtered))
        page_df = (
            filtered.sort_values(sort_col, ascending=sort_asc)
            .iloc[offset : offset + limit]
            .drop(columns=["_search_blob"])
        )
        return {
            "total_rows": total,
            "limit": limit,
            "offset": offset,
            "rows": page_df.where(pd.notna(page_df), None).to_dict(orient="records"),
        }
    except Exception as exc:
        logger.error("Order explorer query failed: %s", exc)
        raise HTTPException(status_code=500, detail="Order explorer query failed.") from None
