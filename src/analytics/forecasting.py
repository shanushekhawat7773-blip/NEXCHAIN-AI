"""Time-series demand forecasting engine with regime-shift governance & CV."""

from __future__ import annotations

import json
import warnings
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from src.config import settings
from src.logger import get_logger

logger = get_logger(__name__)


def _compute_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, float | None]:
    yt = np.asarray(y_true, dtype=float)
    yp = np.asarray(y_pred, dtype=float)
    mae = float(np.mean(np.abs(yt - yp)))
    rmse = float(np.sqrt(np.mean((yt - yp) ** 2)))
    denom = float(np.sum(np.abs(yt)))
    wape = float(np.sum(np.abs(yt - yp)) / denom * 100.0) if denom > 0 else None
    nonzero = yt > 0
    mape = (
        float(np.mean(np.abs((yt[nonzero] - yp[nonzero]) / yt[nonzero])) * 100.0)
        if np.any(nonzero)
        else None
    )
    return {
        "mae": round(mae, 2),
        "rmse": round(rmse, 2),
        "wape_pct": round(wape, 2) if wape is not None else None,
        "mape_pct": round(mape, 2) if mape is not None else None,
    }


def _forecast_seasonal_naive(train: np.ndarray, horizon: int, season: int = 12) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    if len(train) >= season:
        preds = np.array([train[-season + (i % season)] for i in range(horizon)], dtype=float)
    else:
        preds = np.repeat(train[-1], horizon).astype(float)
    resid_std = float(np.std(np.diff(train))) if len(train) > 2 else float(np.std(train))
    step_scale = np.sqrt(np.arange(1, horizon + 1))
    lower = np.maximum(0.0, preds - 1.28 * resid_std * step_scale)
    upper = preds + 1.28 * resid_std * step_scale
    return preds, lower, upper


def _forecast_moving_average(train: np.ndarray, horizon: int, window: int = 3) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    w = min(window, len(train))
    level = float(np.mean(train[-w:]))
    preds = np.repeat(level, horizon).astype(float)
    resid_std = float(np.std(train[-min(12, len(train)):]))
    lower = np.maximum(0.0, preds - 1.28 * resid_std)
    upper = preds + 1.28 * resid_std
    return preds, lower, upper


def _forecast_ets(train: np.ndarray, horizon: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    from statsmodels.tsa.holtwinters import ExponentialSmoothing

    use_seasonal = len(train) >= 24
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        model = ExponentialSmoothing(
            train.astype(float),
            trend="add",
            seasonal="add" if use_seasonal else None,
            seasonal_periods=12 if use_seasonal else None,
            initialization_method="estimated",
        )
        fit = model.fit(optimized=True)
        preds = np.maximum(0.0, np.asarray(fit.forecast(horizon), dtype=float))
        resid = train - np.asarray(fit.fittedvalues, dtype=float)
        resid_std = float(np.std(resid)) if len(resid) > 2 else float(np.std(train))
    step_scale = np.sqrt(np.arange(1, horizon + 1))
    lower = np.maximum(0.0, preds - 1.28 * resid_std * step_scale)
    upper = preds + 1.28 * resid_std * step_scale
    return preds, lower, upper


def _forecast_sarima(train: np.ndarray, horizon: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    from statsmodels.tsa.statespace.sarimax import SARIMAX

    seasonal_order = (1, 0, 0, 12) if len(train) >= 26 else (0, 0, 0, 0)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        model = SARIMAX(
            train.astype(float),
            order=(1, 1, 1),
            seasonal_order=seasonal_order,
            enforce_stationarity=False,
            enforce_invertibility=False,
        )
        fit = model.fit(disp=False)
        fc = fit.get_forecast(steps=horizon)
        preds = np.maximum(0.0, np.asarray(fc.predicted_mean, dtype=float))
        ci = np.asarray(fc.conf_int(alpha=0.20), dtype=float)  # 80% prediction interval
        lower = np.maximum(0.0, ci[:, 0])
        upper = np.maximum(preds, ci[:, 1])
    return preds, lower, upper


def _run_model(name: str, train: np.ndarray, horizon: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    if name == "seasonal_naive":
        return _forecast_seasonal_naive(train, horizon)
    if name == "moving_average_3m":
        return _forecast_moving_average(train, horizon, window=3)
    if name == "exponential_smoothing":
        return _forecast_ets(train, horizon)
    if name == "sarima":
        return _forecast_sarima(train, horizon)
    raise ValueError(f"Unknown forecasting model: {name}")


def _evaluate_series(
    series_name: str,
    ts: pd.Series,
    test_horizon: int = 6,
    forecast_horizon: int = 6,
    regime_note: str | None = None,
) -> dict[str, Any]:
    """Run time-based train/test validation across 4 models and forecast forward."""
    # Ensure complete monthly index with zero-demand handling
    full_idx = pd.date_range(ts.index.min(), ts.index.max(), freq="MS")
    ts_full = ts.reindex(full_idx, fill_value=0.0).astype(float)
    y = ts_full.to_numpy()
    dates = [d.strftime("%Y-%m") for d in ts_full.index]

    n_test = min(test_horizon, max(3, len(y) // 5))
    train, test = y[:-n_test], y[-n_test:]
    test_dates = dates[-n_test:]

    model_names = ["seasonal_naive", "moving_average_3m", "exponential_smoothing", "sarima"]
    leaderboard: list[dict[str, Any]] = []
    backtest_preds: dict[str, list[float]] = {}

    for m in model_names:
        try:
            preds, _, _ = _run_model(m, train, n_test)
            metrics = _compute_metrics(test, preds)
            leaderboard.append({"model": m, **metrics})
            backtest_preds[m] = [round(float(x), 1) for x in preds]
        except Exception as exc:
            logger.warning("Forecast model %s failed on %s: %s", m, series_name, exc)

    leaderboard.sort(key=lambda r: (r["wape_pct"] if r["wape_pct"] is not None else 1e9, r["rmse"]))
    best_model = leaderboard[0]["model"] if leaderboard else "seasonal_naive"

    # Refit best model on full history to produce forward forecast + 80% prediction interval
    fc_mean, fc_low, fc_high = _run_model(best_model, y, forecast_horizon)
    hist_cap = max(float(np.max(y)) * 1.5, 1.0)
    if float(np.max(fc_mean)) > hist_cap or float(np.max(fc_high)) > hist_cap * 2.5:
        logger.warning("Forecast for '%s' (%s) exceeded stability cap; falling back to seasonal_naive.", series_name, best_model)
        best_model = "seasonal_naive"
        fc_mean, fc_low, fc_high = _run_model("seasonal_naive", y, forecast_horizon)
    future_dates = [
        d.strftime("%Y-%m")
        for d in pd.date_range(ts_full.index.max() + pd.offsets.MonthBegin(1), periods=forecast_horizon, freq="MS")
    ]

    # Simple trend indicator (compare last 6M vs prior 6M average)
    recent_avg = float(np.mean(y[-min(6, len(y)):]))
    prior_slice = y[-12:-6] if len(y) >= 12 else y[: max(1, len(y) // 2)]
    prior_avg = float(np.mean(prior_slice)) if len(prior_slice) > 0 else recent_avg
    growth_pct = ((recent_avg - prior_avg) / prior_avg * 100.0) if prior_avg > 0 else 0.0

    # Forecast vs recent average signal for inventory planning attention
    fc_avg = float(np.mean(fc_mean))
    fc_vs_recent_pct = ((fc_avg - recent_avg) / recent_avg * 100.0) if recent_avg > 0 else 0.0
    if fc_vs_recent_pct > 10:
        planning_flag = "Increasing Demand — Review Safety Stock"
    elif fc_vs_recent_pct < -10:
        planning_flag = "Declining Demand — Monitor Overstock Risk"
    else:
        planning_flag = "Stable Demand — Maintain Replenishment Cadence"

    # Simple seasonality index by calendar month (for sufficiently long series)
    month_df = pd.DataFrame({"month": ts_full.index.month, "val": y})
    overall_mean = float(np.mean(y)) or 1.0
    seasonality = [
        {"month": int(m), "index": round(float(v / overall_mean), 3)}
        for m, v in month_df.groupby("month")["val"].mean().items()
    ]

    return {
        "series": series_name,
        "history_months": int(len(y)),
        "zero_demand_months": int(np.sum(y == 0)),
        "best_model": best_model,
        "validation_window_months": int(n_test),
        "leaderboard": leaderboard,
        "historical_dates": dates,
        "historical_demand": [round(float(x), 1) for x in y],
        "backtest_dates": test_dates,
        "backtest_predictions": backtest_preds,
        "forecast_dates": future_dates,
        "forecast_demand": [round(float(x), 1) for x in fc_mean],
        "forecast_lower_80": [round(float(x), 1) for x in fc_low],
        "forecast_upper_80": [round(float(x), 1) for x in fc_high],
        "recent_6m_avg": round(recent_avg, 1),
        "prior_6m_avg": round(prior_avg, 1),
        "recent_trend_pct": round(growth_pct, 2),
        "forecast_vs_recent_pct": round(fc_vs_recent_pct, 2),
        "planning_flag": planning_flag,
        "seasonality_index": seasonality,
        "regime_shift_note": regime_note,
    }


def run_demand_forecasting(
    clean_df: pd.DataFrame | None = None,
    artifacts_dir: Path | str | None = None,
) -> dict[str, Any]:
    """Generate validated monthly demand forecasts at global and eligible category levels."""
    settings.ensure_dirs()
    out_dir = Path(artifacts_dir) if artifacts_dir is not None else settings.model_artifacts_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    if clean_df is None:
        parquet_path = settings.processed_dir / "orders_clean.parquet"
        clean_df = pd.read_parquet(parquet_path)

    df = clean_df.copy()
    df["month_ts"] = pd.to_datetime(df["order_date"]).dt.to_period("M").dt.to_timestamp()

    # Global monthly demand (full series + pre-shift stable window)
    total_ts = df.groupby("month_ts")["quantity"].sum().sort_index()
    stable_ts = total_ts[total_ts.index < pd.Timestamp(settings.regime_shift_date)]

    global_full = _evaluate_series(
        "All Categories (Full History)",
        total_ts,
        test_horizon=6,
        forecast_horizon=6,
        regime_note=(
            "Dataset shows an abrupt structural volume drop beginning Oct 2017 "
            "(~5,200 to ~2,100 items/month) due to a catalog assortment transition "
            "(19 categories exit, 18 new categories enter). Forecast uncertainty is elevated."
        ),
    )
    global_pre_shift = _evaluate_series(
        "All Categories (Stable Pre-Oct 2017 Regime)",
        stable_ts,
        test_horizon=6,
        forecast_horizon=6,
        regime_note=(
            "Evaluated exclusively on Jan 2015–Sep 2017 (33 continuous months) "
            "to isolate baseline demand accuracy without the Oct 2017 catalog transition."
        ),
    )

    # Identify eligible vs excluded categories (never forecast short series!)
    cat_month_counts = df.groupby("category_name")["month_ts"].nunique().sort_values(ascending=False)
    eligible_cats = cat_month_counts[cat_month_counts >= settings.min_forecast_months].index.tolist()
    excluded_cats = [
        {"category_name": str(c), "active_months": int(cnt)}
        for c, cnt in cat_month_counts[cat_month_counts < settings.min_forecast_months].items()
    ]

    # Focus category forecasts on continuous stable series (top 15 by volume among eligible)
    cat_vols = (
        df[df["category_name"].isin(eligible_cats)]
        .groupby("category_name")["quantity"]
        .sum()
        .sort_values(ascending=False)
    )
    selected_cats = cat_vols.head(15).index.tolist()

    category_forecasts: dict[str, Any] = {}
    summary_rows: list[dict[str, Any]] = []
    for cat in selected_cats:
        sub = df[df["category_name"] == cat]
        cat_ts = sub.groupby("month_ts")["quantity"].sum().sort_index()
        # Check for sharp Oct 2017 assortment cliff (>60% volume drop after Sep 2017)
        pre_oct = cat_ts[cat_ts.index < pd.Timestamp(settings.regime_shift_date)]
        post_oct = cat_ts[cat_ts.index >= pd.Timestamp(settings.regime_shift_date)]
        ends_early = cat_ts.index.max() < pd.Timestamp("2017-12-01")
        has_cliff = ends_early or (
            len(pre_oct) >= 12
            and len(post_oct) >= 1
            and float(post_oct.mean()) < float(pre_oct.mean()) * 0.35
        )
        if has_cliff and len(pre_oct) >= 24:
            note = (
                "Category experienced an Oct 2017 assortment drop/retirement; "
                "model evaluated on continuous pre-Oct 2017 baseline (Jan 2015–Sep 2017)."
            )
            eval_ts = pre_oct
        else:
            note = "Active category spanning the full Jan 2015–Jan 2018 window."
            eval_ts = cat_ts
        res = _evaluate_series(cat, eval_ts, test_horizon=6, forecast_horizon=6, regime_note=note)
        category_forecasts[cat] = res
        best_row = next((r for r in res["leaderboard"] if r["model"] == res["best_model"]), {})
        summary_rows.append(
            {
                "category_name": cat,
                "active_months": res["history_months"],
                "spans_full_window": not has_cliff,
                "best_model": res["best_model"],
                "wape_pct": best_row.get("wape_pct"),
                "mae": best_row.get("mae"),
                "rmse": best_row.get("rmse"),
                "recent_6m_avg": res["recent_6m_avg"],
                "forecast_next_6m_avg": round(float(np.mean(res["forecast_demand"])), 1),
                "forecast_vs_recent_pct": res["forecast_vs_recent_pct"],
                "planning_flag": res["planning_flag"],
            }
        )

    payload = {
        "methodology": (
            "Monthly unit demand forecasting using 4 models (Seasonal Naive baseline, 3-Month Moving Average, "
            "Holt-Winters Exponential Smoothing, and SARIMA) evaluated on chronological holdout windows. "
            "Zero-demand months are preserved explicitly. Categories with fewer than 24 observed months are "
            "excluded to avoid unreliable forecasts."
        ),
        "distinction_note": (
            "Demand forecasting predicts expected customer unit demand. Full inventory optimization "
            "additionally requires supplier lead times, unit holding costs, stockout penalties, and MOQs, "
            "which are not present in the DataCo dataset."
        ),
        "global_full_history": global_full,
        "global_stable_regime": global_pre_shift,
        "category_summary": summary_rows,
        "category_forecasts": category_forecasts,
        "excluded_short_history_categories": excluded_cats,
        "eligible_category_count": len(eligible_cats),
        "excluded_category_count": len(excluded_cats),
    }

    (out_dir / "forecast_artifacts.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    logger.info(
        "Forecasting complete | eligible=%d | modeled=%d | excluded=%d",
        len(eligible_cats),
        len(category_forecasts),
        len(excluded_cats),
    )
    return payload
