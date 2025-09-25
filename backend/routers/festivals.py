"""
/api/festivals/{year} — Proxy to live festival APIs with caching.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Path

from backend.services.festival_api import get_festival_service

logger = logging.getLogger("pulsecast.festivals")

router = APIRouter()


@router.get("/festivals/{year}")
async def get_festivals(year: int = Path(..., ge=2020, le=2030)):
    """
    Fetch Indian festivals/holidays for a given year.
    Uses Calendarific (primary) → Nager.Date (fallback) → cached last-known.
    """
    svc = get_festival_service()
    festivals = await svc.get_festivals(year)
    return {
        "year": year,
        "count": len(festivals),
        "festivals": festivals,
        "source": svc.last_source,
    }
