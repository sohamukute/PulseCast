"""
/api/compare — Multi-merchant side-by-side forecast comparison.

Runs forecasts for multiple merchant types in parallel and returns
normalised comparison metrics for dashboard display.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import date

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from backend.config import get_settings
from backend.data.synthetic import SyntheticGenerator, get_available_profiles
from backend.services.forecaster import TimesFMForecaster
from backend.services.festival_api import get_festival_service
from backend.services.salary_detection import detect_salary_days
from backend.services.intelligence import compute_basic_stats, compute_forecast_summary

router = APIRouter()
logger = logging.getLogger("pulsecast.compare")

# Singleton forecaster
_forecaster: TimesFMForecaster | None = None


def _get_forecaster() -> TimesFMForecaster:
    global _forecaster
    if _forecaster is None:
        _forecaster = TimesFMForecaster()
    return _forecaster


class CompareRequest(BaseModel):
    """Compare multiple merchant types side-by-side."""
    merchant_types: list[str] = Field(
        default=["kirana", "restaurant", "pharmacy", "general"],
        min_length=1,
        max_length=6,
        description="List of merchant types to compare",
    )
    days: int = Field(default=365, ge=90, le=730, description="Days of historical data")
    horizon: int = Field(default=30, ge=1, le=90, description="Forecast horizon")


class MerchantResult(BaseModel):
    """Forecast + stats for a single merchant type."""
    merchant_type: str
    summary: dict
    forecast_summary: dict
    salary_days: list[int]
    forecast_dates: list[str]
    forecast_mean: list[float]
    engine: str


class CompareResponse(BaseModel):
    """Side-by-side comparison result."""
    merchants: list[MerchantResult]
    available_profiles: dict[str, str]
    comparison: dict


@router.post("/compare", response_model=CompareResponse)
async def compare_merchants(req: CompareRequest):
    """
    Compare forecasts across multiple merchant types.

    Generates synthetic NPCI-calibrated data for each type, runs forecast,
    and returns normalised comparison metrics.
    """
    available = get_available_profiles()

    # Validate merchant types
    invalid = [m for m in req.merchant_types if m not in available]
    if invalid:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid merchant types: {invalid}. Available: {list(available.keys())}",
        )

    results: list[MerchantResult] = []
    forecaster = _get_forecaster()
    settings = get_settings()

    # Fetch festivals once
    festival_dates = {}
    try:
        svc = get_festival_service()
        current_year = date.today().year
        festival_dates = await svc.get_festival_dates(current_year)
    except Exception as exc:
        logger.warning("Festival fetch failed for comparison: %s", exc)

    for mtype in req.merchant_types:
        try:
            # Generate synthetic data
            gen = SyntheticGenerator(seed=hash(mtype) % 10000)
            df = await gen.generate(
                merchant_type=mtype,
                n_days=req.days,
                end_date=date.today(),
            )

            # Detect salary days
            salary_days = detect_salary_days(df)

            # Run forecast
            fc_result = await forecaster.forecast(
                daily_data=df,
                horizon=req.horizon,
                festival_dates=festival_dates if festival_dates else None,
                salary_days=salary_days if salary_days else None,
            )

            # Compute summaries
            summary = compute_basic_stats(df)
            fc_summary = compute_forecast_summary(df, fc_result)

            results.append(MerchantResult(
                merchant_type=mtype,
                summary=summary,
                forecast_summary=fc_summary,
                salary_days=salary_days,
                forecast_dates=fc_result["dates"],
                forecast_mean=fc_result["mean"],
                engine=fc_result["engine"],
            ))

        except Exception as exc:
            logger.exception("Comparison failed for %s", mtype)
            # Include error result so other types still return
            results.append(MerchantResult(
                merchant_type=mtype,
                summary={"error": str(exc)},
                forecast_summary={},
                salary_days=[],
                forecast_dates=[],
                forecast_mean=[],
                engine="error",
            ))

    # ── Cross-merchant comparison metrics ────────────────────────
    comparison = _build_comparison(results)

    return CompareResponse(
        merchants=results,
        available_profiles=available,
        comparison=comparison,
    )


def _build_comparison(results: list[MerchantResult]) -> dict:
    """Build normalised comparison metrics across merchants."""
    if not results:
        return {}

    valid = [r for r in results if r.forecast_mean and r.summary.get("avg_daily_txns")]

    if not valid:
        return {"note": "No valid forecasts to compare"}

    comparison = {
        "highest_volume": max(valid, key=lambda r: r.summary.get("avg_daily_txns", 0)).merchant_type,
        "lowest_volume": min(valid, key=lambda r: r.summary.get("avg_daily_txns", 0)).merchant_type,
        "highest_growth": None,
        "rankings": {},
    }

    # Growth ranking (forecast avg vs historical avg)
    growth_map = {}
    for r in valid:
        fc_summary = r.forecast_summary
        if fc_summary and "forecast_vs_historical" in fc_summary:
            growth_map[r.merchant_type] = fc_summary["forecast_vs_historical"].get("change_pct", 0)

    if growth_map:
        comparison["highest_growth"] = max(growth_map, key=growth_map.get)
        comparison["rankings"]["by_growth"] = dict(
            sorted(growth_map.items(), key=lambda x: x[1], reverse=True)
        )

    # Volume ranking
    vol_map = {r.merchant_type: r.summary.get("avg_daily_txns", 0) for r in valid}
    comparison["rankings"]["by_volume"] = dict(
        sorted(vol_map.items(), key=lambda x: x[1], reverse=True)
    )

    # Revenue ranking
    rev_map = {r.merchant_type: r.summary.get("avg_daily_revenue", 0) for r in valid}
    comparison["rankings"]["by_revenue"] = dict(
        sorted(rev_map.items(), key=lambda x: x[1], reverse=True)
    )

    return comparison
