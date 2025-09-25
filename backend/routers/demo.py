"""
/api/demo — Synthetic data (NPCI-calibrated) for demonstration.
"""

from __future__ import annotations

import logging
from datetime import date

from fastapi import APIRouter, Query

from backend.data.synthetic import SyntheticGenerator

logger = logging.getLogger("pulsecast.demo")

router = APIRouter()


@router.get("/demo")
async def demo_data(
    merchant_type: str = Query("kirana", description="Merchant type: kirana, restaurant, pharmacy, general"),
    days: int = Query(365, ge=90, le=730, description="Days of historical data to generate"),
):
    """
    Generate NPCI-calibrated synthetic merchant transaction data.
    Returns daily_data ready for forecasting.
    """
    generator = SyntheticGenerator()
    daily_df = await generator.generate(
        merchant_type=merchant_type,
        n_days=days,
        end_date=date.today(),
    )

    records = daily_df.to_dict(orient="records")
    for r in records:
        r["date"] = r["date"].isoformat() if hasattr(r["date"], "isoformat") else str(r["date"])

    summary = {
        "merchant_type": merchant_type,
        "total_days": len(records),
        "date_range": {
            "start": records[0]["date"] if records else None,
            "end": records[-1]["date"] if records else None,
        },
        "total_transactions": int(daily_df["txn_count"].sum()),
        "total_revenue": round(float(daily_df["revenue"].sum()), 2),
        "avg_daily_txns": round(float(daily_df["txn_count"].mean()), 1),
        "avg_daily_revenue": round(float(daily_df["revenue"].mean()), 2),
        "is_synthetic": True,
    }

    return {"summary": summary, "daily_data": records}
