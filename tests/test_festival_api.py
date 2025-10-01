"""
Tests for dynamic festival API integration.
"""

import pytest
import pytest_asyncio
import time
from unittest.mock import AsyncMock, patch, MagicMock

from backend.services.festival_api import (
    FestivalService,
    _classify_impact,
    _impact_multiplier,
)


class TestImpactClassification:
    """Test festival impact categorization."""

    def test_high_impact_diwali(self):
        assert _classify_impact("Diwali") == "high"

    def test_high_impact_holi(self):
        assert _classify_impact("Holi Festival") == "high"

    def test_high_impact_eid(self):
        assert _classify_impact("Eid al-Fitr") == "high"

    def test_high_impact_christmas(self):
        assert _classify_impact("Christmas Day") == "high"

    def test_high_impact_navratri(self):
        assert _classify_impact("Navratri") == "high"

    def test_medium_impact_republic_day(self):
        assert _classify_impact("Republic Day") == "medium"

    def test_medium_impact_independence_day(self):
        assert _classify_impact("Independence Day") == "medium"

    def test_medium_impact_gandhi_jayanti(self):
        assert _classify_impact("Gandhi Jayanti") == "medium"

    def test_medium_impact_shivaratri(self):
        assert _classify_impact("Maha Shivaratri") == "medium"

    def test_low_impact_unknown(self):
        assert _classify_impact("Some Random Holiday") == "low"

    def test_case_insensitive(self):
        assert _classify_impact("DIWALI") == "high"
        assert _classify_impact("republic day") == "medium"


class TestImpactMultiplier:
    def test_high(self):
        assert _impact_multiplier("high") == 2.5

    def test_medium(self):
        assert _impact_multiplier("medium") == 1.8

    def test_low(self):
        assert _impact_multiplier("low") == 1.3

    def test_unknown(self):
        assert _impact_multiplier("unknown") == 1.0


@pytest.mark.asyncio
class TestFestivalService:
    """Test festival service with mocked API responses."""

    async def test_calendarific_parsing(self):
        """Test parsing Calendarific API response."""
        mock_response = {
            "response": {
                "holidays": [
                    {
                        "name": "Diwali",
                        "date": {"iso": "2025-10-20"},
                        "type": ["National holiday", "Hindu"],
                    },
                    {
                        "name": "Holi",
                        "date": {"iso": "2025-03-14"},
                        "type": ["National holiday", "Hindu"],
                    },
                    {
                        "name": "Republic Day",
                        "date": {"iso": "2025-01-26"},
                        "type": ["National holiday"],
                    },
                ]
            }
        }

        svc = FestivalService()

        with patch.object(svc, "_settings") as mock_settings:
            mock_settings.calendarific_api_key = "test_key"
            mock_settings.country_code = "IN"
            mock_settings.cache_ttl = 86400

            mock_client = AsyncMock()
            mock_resp = MagicMock()
            mock_resp.json.return_value = mock_response
            mock_resp.raise_for_status = MagicMock()
            mock_client.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client.__aexit__ = AsyncMock(return_value=None)
            mock_client.get = AsyncMock(return_value=mock_resp)

            with patch("backend.services.festival_api.httpx.AsyncClient", return_value=mock_client):
                festivals = await svc.get_festivals(2025)

        assert len(festivals) == 3
        assert festivals[0]["date"] == "2025-01-26"  # Sorted by date
        assert festivals[0]["name"] == "Republic Day"
        assert festivals[0]["impact_category"] == "medium"

        # Diwali should be high impact
        diwali = [f for f in festivals if f["name"] == "Diwali"][0]
        assert diwali["impact_category"] == "high"

    async def test_caching(self):
        """Test that caching works correctly."""
        svc = FestivalService()
        test_data = [
            {"date": "2025-01-26", "name": "Republic Day", "type": [], "impact_category": "medium"}
        ]

        # Manually populate cache
        svc._cache[2025] = (time.time(), test_data)

        with patch.object(svc, "_settings") as mock_settings:
            mock_settings.cache_ttl = 86400
            festivals = await svc.get_festivals(2025)

        assert festivals == test_data
        assert svc.last_source == "cache"

    async def test_stale_cache_fallback(self):
        """When APIs fail, stale cache should be used."""
        svc = FestivalService()
        test_data = [
            {"date": "2025-01-26", "name": "Republic Day", "type": [], "impact_category": "medium"}
        ]

        # Set stale cache (expired TTL)
        svc._cache[2025] = (time.time() - 200000, test_data)

        with patch.object(svc, "_settings") as mock_settings:
            mock_settings.calendarific_api_key = ""
            mock_settings.country_code = "IN"
            mock_settings.cache_ttl = 86400

            # Nager will fail
            with patch.object(svc, "_fetch_nager", side_effect=Exception("API down")):
                festivals = await svc.get_festivals(2025)

        assert festivals == test_data
        assert svc.last_source == "cache_stale"

    async def test_get_festival_dates_convenience(self):
        """Test convenience method returns dict with multipliers."""
        svc = FestivalService()
        test_data = [
            {"date": "2025-10-20", "name": "Diwali", "type": ["Hindu"], "impact_category": "high"}
        ]
        svc._cache[2025] = (time.time(), test_data)

        with patch.object(svc, "_settings") as mock_settings:
            mock_settings.cache_ttl = 86400
            result = await svc.get_festival_dates(2025)

        assert "2025-10-20" in result
        assert result["2025-10-20"]["name"] == "Diwali"
        assert result["2025-10-20"]["impact_multiplier"] == 2.5

    async def test_empty_api_key_skips_calendarific(self):
        """Without API key, should skip Calendarific and try Nager."""
        svc = FestivalService()

        with patch.object(svc, "_settings") as mock_settings:
            mock_settings.calendarific_api_key = ""
            mock_settings.country_code = "IN"
            mock_settings.cache_ttl = 86400

            with patch.object(svc, "_fetch_nager", new_callable=AsyncMock, return_value=[]) as mock_nager:
                festivals = await svc.get_festivals(2025)

        mock_nager.assert_awaited_once_with(2025)
        assert festivals == []
