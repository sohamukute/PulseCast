"""
Tests for CP5 — LRU Forecast Cache service.
"""

from __future__ import annotations

import time
import pytest

from backend.services.cache import ForecastCache, get_forecast_cache


class TestCacheKeyGeneration:
    """Tests for deterministic cache key generation."""

    def test_same_inputs_produce_same_key(self):
        data = [{"date": "2024-01-01", "txn_count": 100, "revenue": 5000}]
        k1 = ForecastCache.make_key(data, 30)
        k2 = ForecastCache.make_key(data, 30)
        assert k1 == k2

    def test_different_horizon_different_key(self):
        data = [{"date": "2024-01-01", "txn_count": 100, "revenue": 5000}]
        k1 = ForecastCache.make_key(data, 30)
        k2 = ForecastCache.make_key(data, 60)
        assert k1 != k2

    def test_different_data_different_key(self):
        d1 = [{"date": "2024-01-01", "txn_count": 100, "revenue": 5000}]
        d2 = [{"date": "2024-01-01", "txn_count": 200, "revenue": 10000}]
        k1 = ForecastCache.make_key(d1, 30)
        k2 = ForecastCache.make_key(d2, 30)
        assert k1 != k2

    def test_festival_dates_change_key(self):
        data = [{"date": "2024-01-01", "txn_count": 100, "revenue": 5000}]
        k1 = ForecastCache.make_key(data, 30)
        k2 = ForecastCache.make_key(data, 30, festival_dates={"2024-01-26": {}})
        assert k1 != k2

    def test_salary_days_change_key(self):
        data = [{"date": "2024-01-01", "txn_count": 100, "revenue": 5000}]
        k1 = ForecastCache.make_key(data, 30)
        k2 = ForecastCache.make_key(data, 30, salary_days=[1, 15])
        assert k1 != k2

    def test_empty_data_handled(self):
        k = ForecastCache.make_key([], 30)
        assert isinstance(k, str) and len(k) > 0

    def test_key_is_hex_string(self):
        data = [{"date": "2024-01-01", "txn_count": 100, "revenue": 5000}]
        k = ForecastCache.make_key(data, 30)
        assert len(k) == 16
        int(k, 16)  # should not raise


class TestCacheOperations:
    """Tests for cache get/put/invalidate."""

    def test_put_and_get(self):
        cache = ForecastCache(max_size=10, ttl=3600)
        data = {"mean": [1, 2, 3], "engine": "test"}
        cache.put("key1", data)
        result = cache.get("key1")
        assert result == data

    def test_get_miss_returns_none(self):
        cache = ForecastCache(max_size=10, ttl=3600)
        assert cache.get("nonexistent") is None

    def test_ttl_expiry(self):
        cache = ForecastCache(max_size=10, ttl=1)  # 1 second TTL
        cache.put("key1", {"data": True})
        assert cache.get("key1") is not None
        time.sleep(1.1)
        assert cache.get("key1") is None

    def test_lru_eviction(self):
        cache = ForecastCache(max_size=3, ttl=3600)
        cache.put("a", {"v": 1})
        cache.put("b", {"v": 2})
        cache.put("c", {"v": 3})
        # Cache full. Adding d should evict a (oldest)
        cache.put("d", {"v": 4})
        assert cache.get("a") is None
        assert cache.get("b") is not None
        assert cache.get("d") is not None

    def test_lru_access_order(self):
        cache = ForecastCache(max_size=3, ttl=3600)
        cache.put("a", {"v": 1})
        cache.put("b", {"v": 2})
        cache.put("c", {"v": 3})
        # Access 'a' to make it recently used
        cache.get("a")
        # Adding d should evict b (now least recently used)
        cache.put("d", {"v": 4})
        assert cache.get("a") is not None
        assert cache.get("b") is None

    def test_invalidate_single_key(self):
        cache = ForecastCache(max_size=10, ttl=3600)
        cache.put("k1", {"d": 1})
        cache.put("k2", {"d": 2})
        removed = cache.invalidate("k1")
        assert removed == 1
        assert cache.get("k1") is None
        assert cache.get("k2") is not None

    def test_invalidate_all(self):
        cache = ForecastCache(max_size=10, ttl=3600)
        cache.put("k1", {"d": 1})
        cache.put("k2", {"d": 2})
        cache.put("k3", {"d": 3})
        removed = cache.invalidate()
        assert removed == 3
        assert cache.get("k1") is None
        assert cache.get("k2") is None

    def test_invalidate_nonexistent_key(self):
        cache = ForecastCache(max_size=10, ttl=3600)
        assert cache.invalidate("nope") == 0

    def test_update_existing_key(self):
        cache = ForecastCache(max_size=10, ttl=3600)
        cache.put("k1", {"v": 1})
        cache.put("k1", {"v": 2})
        assert cache.get("k1") == {"v": 2}


class TestCacheStats:
    """Tests for cache statistics."""

    def test_initial_stats(self):
        cache = ForecastCache(max_size=10, ttl=3600)
        stats = cache.stats()
        assert stats["size"] == 0
        assert stats["hits"] == 0
        assert stats["misses"] == 0
        assert stats["evictions"] == 0
        assert stats["max_size"] == 10
        assert stats["ttl_seconds"] == 3600

    def test_hit_miss_tracking(self):
        cache = ForecastCache(max_size=10, ttl=3600)
        cache.put("k1", {"v": 1})

        cache.get("k1")  # hit
        cache.get("k2")  # miss
        cache.get("k1")  # hit

        stats = cache.stats()
        assert stats["hits"] == 2
        assert stats["misses"] == 1
        assert stats["hit_rate_pct"] == pytest.approx(66.7, abs=0.1)

    def test_eviction_tracking(self):
        cache = ForecastCache(max_size=2, ttl=3600)
        cache.put("a", {"v": 1})
        cache.put("b", {"v": 2})
        cache.put("c", {"v": 3})  # evicts a
        assert cache.stats()["evictions"] == 1


class TestSingleton:
    """Test singleton pattern."""

    def test_get_forecast_cache_returns_same_instance(self):
        c1 = get_forecast_cache()
        c2 = get_forecast_cache()
        assert c1 is c2
