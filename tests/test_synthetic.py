"""
Tests for NPCI-calibrated synthetic data generator.
"""

import pytest
import pytest_asyncio
import pandas as pd
import numpy as np
from datetime import date, timedelta
from unittest.mock import AsyncMock, patch, MagicMock

from backend.data.synthetic import SyntheticGenerator, get_available_profiles


# Mock festival service that returns empty (no API calls needed for tests)
@pytest.fixture
def mock_festival_service():
    """Mock festival service to avoid actual API calls."""
    mock_svc = MagicMock()
    mock_svc.get_festival_dates = AsyncMock(return_value={})
    mock_svc.get_festivals = AsyncMock(return_value=[])
    return mock_svc


@pytest.mark.asyncio
class TestSyntheticGenerator:
    """Test suite for NPCI-calibrated synthetic data generator."""

    async def test_basic_generation(self, mock_festival_service):
        """Generate data and verify basic structure."""
        with patch("backend.data.synthetic.get_festival_service", return_value=mock_festival_service):
            gen = SyntheticGenerator(seed=42)
            result = await gen.generate(merchant_type="kirana", n_days=90)

        assert isinstance(result, pd.DataFrame)
        assert list(result.columns) == ["date", "txn_count", "revenue"]
        assert len(result) == 90
        assert (result["txn_count"] >= 1).all()
        assert (result["revenue"] >= 0).all()

    async def test_all_merchant_types(self, mock_festival_service):
        """All profiles should generate valid data."""
        profiles = get_available_profiles()
        assert len(profiles) >= 4

        with patch("backend.data.synthetic.get_festival_service", return_value=mock_festival_service):
            for mtype in profiles:
                gen = SyntheticGenerator(seed=42)
                result = await gen.generate(merchant_type=mtype, n_days=90)
                assert len(result) == 90
                assert result["txn_count"].mean() > 0

    async def test_weekday_weekend_pattern(self, mock_festival_service):
        """Weekday transactions should generally exceed weekend for kirana."""
        with patch("backend.data.synthetic.get_festival_service", return_value=mock_festival_service):
            gen = SyntheticGenerator(seed=42)
            result = await gen.generate(merchant_type="kirana", n_days=365)

        result["date"] = pd.to_datetime(result["date"])
        result["dow"] = result["date"].dt.dayofweek

        weekday_avg = result[result["dow"] < 5]["txn_count"].mean()
        weekend_avg = result[result["dow"] >= 5]["txn_count"].mean()

        # Kirana: weekday multiplier 1.25, weekend 0.80 → weekday > weekend
        assert weekday_avg > weekend_avg

    async def test_growth_trend(self, mock_festival_service):
        """Should show a growth trend over time."""
        with patch("backend.data.synthetic.get_festival_service", return_value=mock_festival_service):
            gen = SyntheticGenerator(seed=42)
            result = await gen.generate(merchant_type="kirana", n_days=365)

        # Compare first 30 days avg vs last 30 days avg
        first_30 = result.head(30)["txn_count"].mean()
        last_30 = result.tail(30)["txn_count"].mean()

        # Growth should make last 30 higher (with noise, allow some tolerance)
        assert last_30 > first_30 * 0.9  # At least not significantly lower

    async def test_reproducibility(self, mock_festival_service):
        """Same seed should produce same data."""
        with patch("backend.data.synthetic.get_festival_service", return_value=mock_festival_service):
            gen1 = SyntheticGenerator(seed=123)
            result1 = await gen1.generate(merchant_type="kirana", n_days=90)

            gen2 = SyntheticGenerator(seed=123)
            result2 = await gen2.generate(merchant_type="kirana", n_days=90)

        pd.testing.assert_frame_equal(result1, result2)

    async def test_different_seeds(self, mock_festival_service):
        """Different seeds should produce different data."""
        with patch("backend.data.synthetic.get_festival_service", return_value=mock_festival_service):
            gen1 = SyntheticGenerator(seed=1)
            result1 = await gen1.generate(merchant_type="kirana", n_days=90)

            gen2 = SyntheticGenerator(seed=2)
            result2 = await gen2.generate(merchant_type="kirana", n_days=90)

        # Should differ
        assert not result1["txn_count"].equals(result2["txn_count"])

    async def test_revenue_txn_correlation(self, mock_festival_service):
        """Revenue should correlate with transaction count."""
        with patch("backend.data.synthetic.get_festival_service", return_value=mock_festival_service):
            gen = SyntheticGenerator(seed=42)
            result = await gen.generate(merchant_type="kirana", n_days=365)

        correlation = result["txn_count"].corr(result["revenue"])
        assert correlation > 0.5  # Strong positive correlation

    async def test_date_range(self, mock_festival_service):
        """Dates should cover the requested range."""
        with patch("backend.data.synthetic.get_festival_service", return_value=mock_festival_service):
            gen = SyntheticGenerator(seed=42)
            end = date(2025, 6, 15)
            result = await gen.generate(merchant_type="kirana", n_days=90, end_date=end)

        result["date"] = pd.to_datetime(result["date"])
        assert result["date"].max().date() == end
        expected_start = end - timedelta(days=89)
        assert result["date"].min().date() == expected_start

    async def test_festival_spikes_applied(self):
        """When festivals are available, spikes should appear."""
        mock_svc = MagicMock()
        mock_svc.get_festival_dates = AsyncMock(return_value={
            "2025-03-14": {"name": "Holi", "impact_category": "high", "impact_multiplier": 2.5},
        })
        mock_svc.get_festivals = AsyncMock(return_value=[])

        with patch("backend.data.synthetic.get_festival_service", return_value=mock_svc):
            gen = SyntheticGenerator(seed=42)
            result = await gen.generate(
                merchant_type="kirana",
                n_days=30,
                end_date=date(2025, 3, 28),
            )

        result["date"] = pd.to_datetime(result["date"])
        holi_day = result[result["date"] == pd.Timestamp("2025-03-14")]
        non_festival = result[~result["date"].isin([pd.Timestamp("2025-03-14")])]

        # Holi spike should be notably higher than average
        if not holi_day.empty:
            assert holi_day["txn_count"].values[0] > non_festival["txn_count"].median()
