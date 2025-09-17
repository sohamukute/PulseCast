"""
Dynamic Festival API Integration — Calendarific + Nager.Date with LRU caching.

Two-tier festival fetching (zero hardcoded dates):
  1. Calendarific (primary) — all festivals + religious holidays for India
  2. Nager.Date (fallback) — public holidays (free, no key)
  3. Cached last-known — final fallback

Each festival gets:
  - date: ISO date string
  - name: festival name
  - type: list of types (e.g., ["National holiday", "Hindu"])
  - impact_category: high / medium / low (for multiplier estimation)
"""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import date, datetime
from functools import lru_cache
from typing import Any

import httpx

from backend.config import get_settings

logger = logging.getLogger("pulsecast.festival_api")

# ── High-impact festivals for India (for impact categorization) ─────
# NOT hardcoded dates — only names for classification
_HIGH_IMPACT_NAMES = {
    "diwali", "deepavali", "deepawali",
    "holi",
    "dussehra", "dasara", "vijayadashami",
    "eid", "eid al-fitr", "eid ul-fitr", "eid al-adha", "eid ul-adha", "ramadan",
    "christmas", "xmas",
    "navratri", "navaratri",
    "ganesh chaturthi", "vinayaka chaturthi",
    "onam",
    "pongal", "makar sankranti", "sankranti",
    "raksha bandhan", "rakshabandhan",
    "janmashtami", "krishna janmashtami",
    "durga puja",
    "chhath puja", "chhath",
    "baisakhi", "vaisakhi",
    "ugadi", "gudi padwa",
    "lohri",
}

_MEDIUM_IMPACT_NAMES = {
    "republic day",
    "independence day",
    "gandhi jayanti",
    "guru nanak jayanti", "guru nanak gurpurab",
    "mahavir jayanti",
    "buddha purnima", "buddha jayanti", "vesak",
    "karva chauth",
    "dhanteras",
    "maha shivaratri", "mahashivaratri",
    "ram navami",
    "vasant panchami", "saraswati puja",
    "milad un-nabi", "mawlid", "eid milad-un-nabi",
    "muharram",
    "good friday",
    "easter",
}


class FestivalService:
    """Fetches and caches Indian festival data from live APIs."""

    def __init__(self):
        self._cache: dict[int, tuple[float, list[dict]]] = {}  # year → (timestamp, festivals)
        self._settings = get_settings()
        self.last_source: str = "none"

    async def get_festivals(self, year: int) -> list[dict]:
        """
        Get festivals for a year. Tries Calendarific → Nager.Date → cache.
        Returns list of festival dicts with date, name, type, impact_category.
        """
        # Check cache
        if year in self._cache:
            ts, data = self._cache[year]
            if time.time() - ts < self._settings.cache_ttl:
                self.last_source = "cache"
                logger.debug("Festival cache hit for %d", year)
                return data

        festivals: list[dict] = []

        # Tier 1: Calendarific
        if self._settings.calendarific_api_key:
            try:
                festivals = await self._fetch_calendarific(year)
                if festivals:
                    self.last_source = "calendarific"
                    logger.info("Fetched %d festivals from Calendarific for %d", len(festivals), year)
            except Exception as exc:
                logger.warning("Calendarific failed for %d: %s", year, exc)

        # Tier 2: Nager.Date
        if not festivals:
            try:
                festivals = await self._fetch_nager(year)
                if festivals:
                    self.last_source = "nager.date"
                    logger.info("Fetched %d holidays from Nager.Date for %d", len(festivals), year)
            except Exception as exc:
                logger.warning("Nager.Date failed for %d: %s", year, exc)

        # Tier 3: Cached last-known
        if not festivals and year in self._cache:
            _, data = self._cache[year]
            self.last_source = "cache_stale"
            logger.warning("Using stale cache for %d", year)
            return data

        # Cache result
        if festivals:
            self._cache[year] = (time.time(), festivals)

        return festivals

    async def get_festival_dates(self, year: int) -> dict[str, dict]:
        """
        Convenience: returns {ISO_date_str: {name, type, impact_category, impact_multiplier}}.
        """
        festivals = await self.get_festivals(year)
        result = {}
        for f in festivals:
            result[f["date"]] = {
                "name": f["name"],
                "type": f.get("type", []),
                "impact_category": f["impact_category"],
                "impact_multiplier": _impact_multiplier(f["impact_category"]),
            }
        return result

    # ── API Clients ──────────────────────────────────────────────────

    async def _fetch_calendarific(self, year: int) -> list[dict]:
        """Fetch from Calendarific API (free tier: 500/month)."""
        url = "https://calendarific.com/api/v2/holidays"
        params = {
            "api_key": self._settings.calendarific_api_key,
            "country": self._settings.country_code,
            "year": year,
        }

        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
            data = resp.json()

        holidays_raw = data.get("response", {}).get("holidays", [])
        festivals = []
        seen_dates: set[str] = set()

        for h in holidays_raw:
            d = h.get("date", {}).get("iso", "")
            if not d:
                continue
            # Normalize to date-only
            d_str = d[:10]
            if d_str in seen_dates:
                continue
            seen_dates.add(d_str)

            name = h.get("name", "Unknown")
            types = [t.strip() for t in h.get("type", [])]
            category = _classify_impact(name)

            festivals.append({
                "date": d_str,
                "name": name,
                "type": types,
                "impact_category": category,
            })

        return sorted(festivals, key=lambda x: x["date"])

    async def _fetch_nager(self, year: int) -> list[dict]:
        """Fetch from Nager.Date (free, no API key)."""
        url = f"https://date.nager.at/api/v3/PublicHolidays/{year}/{self._settings.country_code}"

        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(url, headers={"User-Agent": "PulseCast/1.0"})
            if resp.status_code == 204:
                logger.info("Nager.Date returned 204 for %s/%d — no data available", self._settings.country_code, year)
                return []
            resp.raise_for_status()
            holidays_raw = resp.json()

        festivals = []
        for h in holidays_raw:
            name = h.get("localName") or h.get("name", "Unknown")
            d_str = h.get("date", "")
            if not d_str:
                continue
            category = _classify_impact(name)
            types = [h.get("type", "Public holiday")]

            festivals.append({
                "date": d_str,
                "name": name,
                "type": types,
                "impact_category": category,
            })

        return sorted(festivals, key=lambda x: x["date"])


# ── Impact classification ────────────────────────────────────────────


def _classify_impact(name: str) -> str:
    """Classify a festival name into high/medium/low impact category."""
    name_lower = name.strip().lower()
    for keyword in _HIGH_IMPACT_NAMES:
        # Use word-boundary-like matching to avoid substring false positives
        # e.g., "holi" should not match "holiday"
        import re
        if re.search(r'(?:^|\W)' + re.escape(keyword) + r'(?:$|\W)', name_lower):
            return "high"
    for keyword in _MEDIUM_IMPACT_NAMES:
        import re
        if re.search(r'(?:^|\W)' + re.escape(keyword) + r'(?:$|\W)', name_lower):
            return "medium"
    return "low"


def _impact_multiplier(category: str) -> float:
    """Default multiplier by category — refined per-merchant in CP3."""
    return {"high": 2.5, "medium": 1.8, "low": 1.3}.get(category, 1.0)


# ── Singleton ────────────────────────────────────────────────────────

_service: FestivalService | None = None


def get_festival_service() -> FestivalService:
    global _service
    if _service is None:
        _service = FestivalService()
    return _service
