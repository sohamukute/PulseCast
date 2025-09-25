"""
/api/insights — Business Intelligence metrics, alerts, savings simulator.

Full CP4 endpoint returning:
  - Basic stats + forecast summary
  - Surge detection (z-score based)
  - Festival before/after impact analysis
  - Actionable alerts (festival prep, surge warning, salary day, trend)
  - Financial savings estimate (emergency loan, stockout, inventory)
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from backend.services.intelligence import (
    compute_basic_stats,
    compute_full_insights,
    detect_surges,
    compute_savings,
    generate_alerts,
    compute_festival_impact,
    compute_forecast_summary,
)

router = APIRouter()
logger = logging.getLogger("pulsecast.insights_router")


class InsightsRequest(BaseModel):
    daily_data: list[dict]
    forecast_data: dict | None = Field(default=None, description="Forecast result from /api/forecast")
    festival_dates: dict[str, dict] | None = Field(default=None, description="Festival dates dict")
    salary_days: list[int] | None = Field(default=None, description="Detected salary days")


@router.post("/insights")
async def get_insights(req: InsightsRequest):
    """
    Compute full BI insights: stats, surges, festival impact, alerts, and savings.

    Optionally accepts forecast data to generate forecast-aware alerts and summaries.
    """
    import pandas as pd

    if not req.daily_data:
        raise HTTPException(status_code=400, detail="daily_data cannot be empty")

    try:
        df = pd.DataFrame(req.daily_data)
        required = {"date", "txn_count", "revenue"}
        missing = required - set(df.columns)
        if missing:
            raise HTTPException(
                status_code=400,
                detail=f"Missing required columns: {missing}",
            )

        result = compute_full_insights(
            daily_data=df,
            forecast_data=req.forecast_data,
            festival_dates=req.festival_dates,
            salary_days=req.salary_days,
        )

        return result

    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Insights computation failed")
        raise HTTPException(status_code=500, detail=f"Insights computation failed: {exc}")


@router.post("/insights/surges")
async def get_surges(req: InsightsRequest):
    """Detect transaction surges in historical data."""
    import pandas as pd

    if not req.daily_data:
        raise HTTPException(status_code=400, detail="daily_data cannot be empty")

    try:
        df = pd.DataFrame(req.daily_data)
        return {"surges": detect_surges(df)}
    except Exception as exc:
        logger.exception("Surge detection failed")
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/insights/savings")
async def get_savings(req: InsightsRequest):
    """Compute financial savings estimate from forecasting."""
    import pandas as pd

    if not req.daily_data:
        raise HTTPException(status_code=400, detail="daily_data cannot be empty")

    try:
        df = pd.DataFrame(req.daily_data)
        return compute_savings(df, forecast_data=req.forecast_data, festival_dates=req.festival_dates)
    except Exception as exc:
        logger.exception("Savings computation failed")
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/insights/alerts")
async def get_alerts(req: InsightsRequest):
    """Generate actionable business alerts."""
    import pandas as pd

    if not req.daily_data:
        raise HTTPException(status_code=400, detail="daily_data cannot be empty")

    try:
        df = pd.DataFrame(req.daily_data)
        alerts = generate_alerts(
            df,
            forecast_data=req.forecast_data,
            festival_dates=req.festival_dates,
            salary_days=req.salary_days,
        )
        return {"alerts": alerts, "count": len(alerts)}
    except Exception as exc:
        logger.exception("Alert generation failed")
        raise HTTPException(status_code=500, detail=str(exc))
