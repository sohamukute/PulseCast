"""
LRU Forecast Cache — in-memory caching for forecast results.

Architecture (from system diagram):
  - Hash-based key from request parameters (data fingerprint + horizon + festival hash)
  - TTL-based expiry from config.cache_ttl
  - Thread-safe with max size eviction
  - Cache stats for health endpoint monitoring
"""

from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
from collections import OrderedDict
from typing import Any

from backend.config import get_settings

logger = logging.getLogger("pulsecast.cache")

_MAX_CACHE_SIZE = 256  # max cached forecasts in memory


class ForecastCache:
    """Thread-safe LRU forecast cache with TTL eviction."""

    def __init__(self, max_size: int = _MAX_CACHE_SIZE, ttl: int | None = None):
        self._max_size = max_size
        self._ttl = ttl or get_settings().cache_ttl
        self._cache: OrderedDict[str, tuple[float, dict]] = OrderedDict()
        self._lock = threading.Lock()
        self._hits = 0
        self._misses = 0
        self._evictions = 0

    # ── Key generation ───────────────────────────────────────────────

    @staticmethod
    def make_key(
        daily_data: list[dict],
        horizon: int,
        festival_dates: dict | None = None,
        salary_days: list[int] | None = None,
    ) -> str:
        """Generate a deterministic cache key from request parameters."""
        # Data fingerprint: hash of date range + count + total txns
        if daily_data:
            n = len(daily_data)
            first_date = daily_data[0].get("date", "") if daily_data else ""
            last_date = daily_data[-1].get("date", "") if daily_data else ""
            total_txn = sum(r.get("txn_count", 0) for r in daily_data)
            total_rev = sum(r.get("revenue", 0) for r in daily_data)
            data_sig = f"{n}:{first_date}:{last_date}:{total_txn}:{total_rev:.2f}"
        else:
            data_sig = "empty"

        # Festival fingerprint
        fest_sig = ""
        if festival_dates:
            fest_keys = sorted(festival_dates.keys())
            fest_sig = ",".join(fest_keys[:20])  # cap to avoid huge keys

        # Salary fingerprint
        sal_sig = ",".join(str(s) for s in sorted(salary_days)) if salary_days else ""

        raw = f"{data_sig}|{horizon}|{fest_sig}|{sal_sig}"
        return hashlib.sha256(raw.encode()).hexdigest()[:16]

    # ── Cache operations ─────────────────────────────────────────────

    def get(self, key: str) -> dict | None:
        """Retrieve cached forecast. Returns None on miss or expired entry."""
        with self._lock:
            if key not in self._cache:
                self._misses += 1
                return None

            ts, data = self._cache[key]
            if time.time() - ts > self._ttl:
                # Expired
                del self._cache[key]
                self._misses += 1
                self._evictions += 1
                return None

            # Move to end (most recently used)
            self._cache.move_to_end(key)
            self._hits += 1
            logger.debug("Cache HIT: %s", key)
            return data

    def put(self, key: str, data: dict) -> None:
        """Store forecast result in cache."""
        with self._lock:
            if key in self._cache:
                self._cache.move_to_end(key)
                self._cache[key] = (time.time(), data)
                return

            # Evict oldest if at capacity
            while len(self._cache) >= self._max_size:
                evicted_key, _ = self._cache.popitem(last=False)
                self._evictions += 1
                logger.debug("Cache EVICT: %s", evicted_key)

            self._cache[key] = (time.time(), data)
            logger.debug("Cache PUT: %s (size=%d)", key, len(self._cache))

    def invalidate(self, key: str | None = None) -> int:
        """Invalidate a specific key or the entire cache. Returns count of removed entries."""
        with self._lock:
            if key is not None:
                if key in self._cache:
                    del self._cache[key]
                    return 1
                return 0
            else:
                count = len(self._cache)
                self._cache.clear()
                logger.info("Cache cleared: %d entries removed", count)
                return count

    def stats(self) -> dict:
        """Return cache statistics for health endpoint."""
        with self._lock:
            total_requests = self._hits + self._misses
            hit_rate = round(self._hits / max(total_requests, 1) * 100, 1)
            return {
                "size": len(self._cache),
                "max_size": self._max_size,
                "ttl_seconds": self._ttl,
                "hits": self._hits,
                "misses": self._misses,
                "evictions": self._evictions,
                "hit_rate_pct": hit_rate,
            }


# ── Singleton ────────────────────────────────────────────────────────

_forecast_cache: ForecastCache | None = None


def get_forecast_cache() -> ForecastCache:
    """Get or create the singleton forecast cache."""
    global _forecast_cache
    if _forecast_cache is None:
        _forecast_cache = ForecastCache()
    return _forecast_cache
