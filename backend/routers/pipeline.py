"""
/api/pipeline — Full orchestration endpoint.

Single-call pipeline: data → salary detection → festival fetch → forecast → full BI insights.
This is the primary endpoint for the Streamlit dashboard — one request, complete result.
"""

from __future__ import annotations

import logging
from datetime import date, timedelta

from fastapi import APIRouter, HTTPException, BackgroundTasks
from pydantic import BaseModel, Field

from backend.config import get_settings
from backend.services.cache import ForecastCache, get_forecast_cache
from backend.services.forecaster import TimesFMForecaster
from backend.services.festival_api import get_festival_service
from backend.services.salary_detection import detect_salary_days, get_salary_day_summary
from backend.services.intelligence import compute_full_insights, compute_basic_stats

router = APIRouter()
logger = logging.getLogger("pulsecast.pipeline")

# Singleton forecaster
_forecaster: TimesFMForecaster | None = None


def _get_forecaster() -> TimesFMForecaster:
    global _forecaster
    if _forecaster is None:
        _forecaster = TimesFMForecaster()
    return _forecaster


# ── Request / Response Models ────────────────────────────────────────


class PipelineRequest(BaseModel):
    """Full pipeline request — provide daily_data, get everything back."""
    daily_data: list[dict] = Field(
        ..., min_length=7, description="Daily records [{date, txn_count, revenue}, ...]"
    )
    horizon: int = Field(default=30, ge=1, le=90, description="Forecast horizon in days")
    include_festivals: bool = Field(default=True, description="Fetch live festival data")
    include_salary_detection: bool = Field(default=True, description="Auto-detect salary days")
    merchant_type: str | None = Field(default=None, description="Merchant type label (for context)")
    use_cache: bool = Field(default=True, description="Use forecast cache if available")


class PipelineResponse(BaseModel):
    """Complete pipeline result — everything the dashboard needs."""
    # Data summary
    summary: dict
    # Salary detection
    salary_days: list[int]
    salary_summary: dict
    # Festival data
    festivals: dict
    festival_source: str
    # Forecast
    forecast: dict
    # Full BI insights
    insights: dict
    # Pipeline metadata
    meta: dict


@router.post("/pipeline", response_model=PipelineResponse)
async def run_pipeline(req: PipelineRequest, background_tasks: BackgroundTasks):
    """
    **Full analysis pipeline** — one request, complete result.

    Orchestrates:
    1. Validate & summarise input data
    2. Auto-detect salary days (autocorrelation-based)
    3. Fetch live festival data from Calendarific / Nager.Date
    4. Run TimesFM / Statistical forecast (with cache)
    5. Compute full BI insights (surges, alerts, savings, festival impact)

    This is the primary endpoint for the Streamlit dashboard.
    """
    import pandas as pd

    settings = get_settings()
    cache = get_forecast_cache()

    # ── 1. Validate & Build DataFrame ────────────────────────────
    try:
        df = pd.DataFrame(req.daily_data)
        required = {"date", "txn_count", "revenue"}
        missing = required - set(df.columns)
        if missing:
            raise HTTPException(
                status_code=400,
                detail=f"Missing required columns: {missing}. Got: {list(df.columns)}",
            )
        df["date"] = pd.to_datetime(df["date"])
        df = df.sort_values("date").reset_index(drop=True)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid daily_data: {exc}")

    if len(df) < 7:
        raise HTTPException(
            status_code=400,
            detail=f"Need at least 7 days of data, got {len(df)}. "
                   f"Recommended minimum: {settings.history_min_days} days.",
        )

    # ── 2. Basic Summary ─────────────────────────────────────────
    summary = compute_basic_stats(df)
    summary["merchant_type"] = req.merchant_type

    # ── 3. Salary Detection ──────────────────────────────────────
    salary_days: list[int] = []
    salary_summary: dict = {}
    if req.include_salary_detection:
        try:
            salary_days = detect_salary_days(df)
            salary_summary = get_salary_day_summary(df, salary_days)
        except Exception as exc:
            logger.warning("Salary detection failed: %s", exc)
            salary_summary = {"error": str(exc)}

    # ── 4. Festival Data ─────────────────────────────────────────
    festival_dates: dict = {}
    festival_source = "none"
    if req.include_festivals:
        try:
            svc = get_festival_service()
            # Fetch for all years in data range + forecast period
            years_in_data = set(df["date"].dt.year.tolist())
            # Also include forecast period year(s)
            last_date = df["date"].max()
            forecast_end = last_date + timedelta(days=req.horizon)
            years_in_data.add(forecast_end.year)

            for year in sorted(years_in_data):
                year_fests = await svc.get_festival_dates(int(year))
                festival_dates.update(year_fests)

            festival_source = svc.last_source
        except Exception as exc:
            logger.warning("Festival fetch failed: %s", exc)
            festival_source = f"error: {exc}"

    # ── 5. Forecast (with cache) ─────────────────────────────────
    cache_key = cache.make_key(
        req.daily_data, req.horizon,
        festival_dates=festival_dates if festival_dates else None,
        salary_days=salary_days if salary_days else None,
    )

    forecast_result = None
    if req.use_cache:
        forecast_result = cache.get(cache_key)
        if forecast_result:
            logger.info("Pipeline using cached forecast [%s]", cache_key)

    if forecast_result is None:
        try:
            forecaster = _get_forecaster()
            forecast_result = await forecaster.forecast(
                daily_data=df,
                horizon=req.horizon,
                festival_dates=festival_dates if festival_dates else None,
                salary_days=salary_days if salary_days else None,
            )
            # Cache the result
            cache.put(cache_key, forecast_result)
        except Exception as exc:
            logger.exception("Forecast failed in pipeline")
            raise HTTPException(status_code=500, detail=f"Forecast engine failed: {exc}")

    # ── 6. Full BI Insights ──────────────────────────────────────
    try:
        insights = compute_full_insights(
            daily_data=df,
            forecast_data=forecast_result,
            festival_dates=festival_dates if festival_dates else None,
            salary_days=salary_days if salary_days else None,
        )
    except Exception as exc:
        logger.exception("Insights computation failed in pipeline")
        insights = {"error": str(exc)}

    # ── 7. Pipeline Metadata ─────────────────────────────────────
    meta = {
        "horizon": req.horizon,
        "engine": forecast_result.get("engine", "unknown"),
        "holiday_adjusted": forecast_result.get("holiday_adjusted", False),
        "context_days": forecast_result.get("context_days", len(df)),
        "cache_hit": forecast_result is not None and req.use_cache,
        "festivals_count": len(festival_dates),
        "salary_days_detected": len(salary_days),
        "data_days": len(df),
    }

    return PipelineResponse(
        summary=summary,
        salary_days=salary_days,
        salary_summary=salary_summary,
        festivals=festival_dates,
        festival_source=festival_source,
        forecast=forecast_result,
        insights=insights,
        meta=meta,
    )
