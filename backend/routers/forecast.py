"""
/api/forecast — Run TimesFM/statistical prediction with holiday covariates.

Accepts parsed daily data, runs dual-engine forecaster (TimesFM preferred,
statistical fallback), applies post-hoc holiday adjustment, returns
30-day forecast with confidence intervals.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from backend.config import get_settings
from backend.services.forecaster import TimesFMForecaster

router = APIRouter()
logger = logging.getLogger("pulsecast.forecast_router")

# Singleton forecaster instance
_forecaster: TimesFMForecaster | None = None


def _get_forecaster() -> TimesFMForecaster:
    global _forecaster
    if _forecaster is None:
        _forecaster = TimesFMForecaster()
    return _forecaster


class ForecastRequest(BaseModel):
    daily_data: list[dict]  # [{date, txn_count, revenue}, ...]
    horizon: int | None = Field(default=None, ge=1, le=90, description="Forecast horizon (days)")
    festival_dates: dict[str, dict] | None = Field(
        default=None, description="Festival dates {ISO_date: {name, impact_category, impact_multiplier}}"
    )
    salary_days: list[int] | None = Field(
        default=None, description="Detected salary day-of-month values"
    )


class ForecastResponse(BaseModel):
    dates: list[str]
    mean: list[float]
    lower_80: list[float]
    upper_80: list[float]
    lower_50: list[float]
    upper_50: list[float]
    revenue_mean: list[float]
    engine: str
    holiday_adjusted: bool
    context_days: int
    avg_revenue_per_txn: float


@router.post("/forecast", response_model=ForecastResponse)
async def run_forecast(req: ForecastRequest):
    """
    Run 30-day forecast on daily transaction data.

    Engines:
      - **TimesFM 2.0** (zero-shot, if HuggingFace auth available)
      - **Statistical** (seasonal decomposition + exponential smoothing)

    Both engines use post-hoc holiday adjustment from festival API data.
    Returns point forecast + 50%/80% confidence intervals.
    """
    import pandas as pd

    if not req.daily_data:
        raise HTTPException(status_code=400, detail="daily_data cannot be empty")

    settings = get_settings()
    min_days = settings.history_min_days

    try:
        df = pd.DataFrame(req.daily_data)
        required = {"date", "txn_count", "revenue"}
        missing = required - set(df.columns)
        if missing:
            raise HTTPException(
                status_code=400,
                detail=f"Missing required columns: {missing}. Got: {list(df.columns)}",
            )

        if len(df) < 7:
            raise HTTPException(
                status_code=400,
                detail=f"Need at least 7 days of data, got {len(df)}. "
                       f"Recommended minimum: {min_days} days.",
            )

        forecaster = _get_forecaster()
        result = await forecaster.forecast(
            daily_data=df,
            horizon=req.horizon,
            festival_dates=req.festival_dates,
            salary_days=req.salary_days,
        )

        return ForecastResponse(**result)

    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Forecast failed")
        raise HTTPException(status_code=500, detail=f"Forecast failed: {exc}")
