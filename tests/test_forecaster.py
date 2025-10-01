"""
Tests for CP3 — TimesFM Forecaster (dual-engine).
Tests the statistical fallback engine extensively since TimesFM model
requires HuggingFace auth (gated model).
"""

import math
from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from backend.services.forecaster import TimesFMForecaster, _StatisticalEngine


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def sample_daily_data() -> pd.DataFrame:
    """Generate 180 days of synthetic daily data with weekly seasonality."""
    np.random.seed(42)
    n_days = 180
    start = date(2024, 1, 1)
    dates = [start + timedelta(days=i) for i in range(n_days)]
    base = 100
    txn_counts = []
    revenues = []

    for i, d in enumerate(dates):
        dow = d.weekday()
        seasonal = 1.2 if dow < 5 else 0.7  # weekday vs weekend
        noise = np.random.normal(0, 10)
        trend = 0.05 * i  # slight upward trend
        txn = max(int(base * seasonal + noise + trend), 10)
        rev = txn * np.random.uniform(150, 250)
        txn_counts.append(txn)
        revenues.append(round(rev, 2))

    return pd.DataFrame({"date": dates, "txn_count": txn_counts, "revenue": revenues})


@pytest.fixture
def short_daily_data() -> pd.DataFrame:
    """30 days of data — below recommended minimum but above absolute minimum."""
    np.random.seed(123)
    n_days = 30
    start = date(2024, 6, 1)
    dates = [start + timedelta(days=i) for i in range(n_days)]
    txns = [max(int(np.random.normal(50, 10)), 5) for _ in range(n_days)]
    revs = [t * 200.0 for t in txns]
    return pd.DataFrame({"date": dates, "txn_count": txns, "revenue": revs})


@pytest.fixture
def festival_dates() -> dict:
    """Sample festival dates overlapping with forecast period."""
    return {
        "2024-07-05": {
            "name": "Test Festival",
            "impact_category": "high",
            "impact_multiplier": 2.0,
        },
        "2024-07-15": {
            "name": "Minor Holiday",
            "impact_category": "low",
            "impact_multiplier": 1.2,
        },
    }


# ---------------------------------------------------------------------------
# Statistical Engine Unit Tests
# ---------------------------------------------------------------------------

class TestStatisticalEngine:
    """Test the statistical fallback engine directly."""

    def test_basic_forecast(self):
        """Engine produces forecast of correct length."""
        engine = _StatisticalEngine()
        history = np.array([100 + np.sin(i / 7 * 2 * math.pi) * 20 for i in range(90)])
        result = engine.forecast(history, horizon=30)

        assert "mean" in result
        assert "lower_80" in result
        assert "upper_80" in result
        assert "lower_50" in result
        assert "upper_50" in result
        assert len(result["mean"]) == 30
        assert len(result["lower_80"]) == 30

    def test_forecast_non_negative(self):
        """All forecast values should be non-negative."""
        engine = _StatisticalEngine()
        history = np.random.normal(100, 20, size=120)
        history = np.maximum(history, 0)
        result = engine.forecast(history, horizon=30)

        assert all(v >= 0 for v in result["mean"])
        assert all(v >= 0 for v in result["lower_80"])
        assert all(v >= 0 for v in result["lower_50"])

    def test_confidence_interval_ordering(self):
        """CI bands should be ordered: lower_80 <= lower_50 <= mean <= upper_50 <= upper_80."""
        engine = _StatisticalEngine()
        history = np.random.normal(100, 15, size=120)
        history = np.maximum(history, 1)
        result = engine.forecast(history, horizon=30)

        for i in range(30):
            assert result["lower_80"][i] <= result["lower_50"][i] + 0.01  # small tolerance
            assert result["lower_50"][i] <= result["mean"][i] + 0.01
            assert result["mean"][i] <= result["upper_50"][i] + 0.01
            assert result["upper_50"][i] <= result["upper_80"][i] + 0.01

    def test_uncertainty_grows_with_horizon(self):
        """Confidence bands should widen over the forecast horizon."""
        engine = _StatisticalEngine()
        history = np.random.normal(100, 10, size=120)
        history = np.maximum(history, 1)
        result = engine.forecast(history, horizon=30)

        # Width at day 1 vs day 30
        width_1 = result["upper_80"][0] - result["lower_80"][0]
        width_30 = result["upper_80"][29] - result["lower_80"][29]
        assert width_30 > width_1

    def test_short_history(self):
        """Engine handles short history (< 14 days)."""
        engine = _StatisticalEngine()
        history = np.array([50, 60, 55, 70, 65, 50, 45, 55, 60, 58])
        result = engine.forecast(history, horizon=10)

        assert len(result["mean"]) == 10
        assert all(v >= 0 for v in result["mean"])

    def test_constant_series(self):
        """Engine handles constant input without errors."""
        engine = _StatisticalEngine()
        history = np.full(90, 100.0)
        result = engine.forecast(history, horizon=15)

        assert len(result["mean"]) == 15
        # Should predict roughly 100
        assert all(80 <= v <= 120 for v in result["mean"])

    def test_trending_series(self):
        """Engine captures upward trend."""
        engine = _StatisticalEngine()
        history = np.arange(1, 91, dtype=float) + np.random.normal(0, 1, 90)
        result = engine.forecast(history, horizon=10)

        # Forecast should continue above last historical value (≈90)
        assert result["mean"][0] > 80

    def test_single_day_horizon(self):
        """Engine works with horizon=1."""
        engine = _StatisticalEngine()
        history = np.random.normal(100, 10, size=60)
        result = engine.forecast(history, horizon=1)

        assert len(result["mean"]) == 1


# ---------------------------------------------------------------------------
# TimesFMForecaster Integration Tests (uses statistical fallback)
# ---------------------------------------------------------------------------

class TestTimesFMForecaster:
    """Test the main forecaster class (uses statistical engine in test env)."""

    @pytest.mark.asyncio
    async def test_basic_forecast(self, sample_daily_data):
        """Forecaster produces valid result dict."""
        forecaster = TimesFMForecaster()
        result = await forecaster.forecast(sample_daily_data)

        assert "dates" in result
        assert "mean" in result
        assert "lower_80" in result
        assert "upper_80" in result
        assert "lower_50" in result
        assert "upper_50" in result
        assert "revenue_mean" in result
        assert "engine" in result
        assert "holiday_adjusted" in result
        assert "context_days" in result
        assert len(result["dates"]) == 30  # default horizon
        assert len(result["mean"]) == 30
        assert result["engine"] in ("statistical", "timesfm")

    @pytest.mark.asyncio
    async def test_custom_horizon(self, sample_daily_data):
        """Forecaster respects custom horizon."""
        forecaster = TimesFMForecaster()
        result = await forecaster.forecast(sample_daily_data, horizon=15)

        assert len(result["dates"]) == 15
        assert len(result["mean"]) == 15

    @pytest.mark.asyncio
    async def test_with_festival_dates(self, sample_daily_data, festival_dates):
        """Forecaster applies holiday adjustment when festival_dates provided."""
        forecaster = TimesFMForecaster()
        result = await forecaster.forecast(
            sample_daily_data, festival_dates=festival_dates
        )

        assert result["holiday_adjusted"] is True

    @pytest.mark.asyncio
    async def test_without_festival_dates(self, sample_daily_data):
        """Forecaster works without festival_dates."""
        forecaster = TimesFMForecaster()
        result = await forecaster.forecast(sample_daily_data)

        assert result["holiday_adjusted"] is False

    @pytest.mark.asyncio
    async def test_with_salary_days(self, sample_daily_data, festival_dates):
        """Forecaster accounts for salary days in adjustment."""
        forecaster = TimesFMForecaster()
        result = await forecaster.forecast(
            sample_daily_data,
            festival_dates=festival_dates,
            salary_days=[1, 15],
        )

        assert result["holiday_adjusted"] is True

    @pytest.mark.asyncio
    async def test_revenue_forecast(self, sample_daily_data):
        """Revenue forecast is proportional to txn forecast."""
        forecaster = TimesFMForecaster()
        result = await forecaster.forecast(sample_daily_data)

        assert len(result["revenue_mean"]) == 30
        assert result["avg_revenue_per_txn"] > 0
        # Revenue should be roughly txn * avg_rev_per_txn (within rounding tolerance)
        for i in range(30):
            expected = result["mean"][i] * result["avg_revenue_per_txn"]
            assert abs(result["revenue_mean"][i] - expected) < 50.0  # generous tolerance for rounding

    @pytest.mark.asyncio
    async def test_short_data(self, short_daily_data):
        """Forecaster handles short data with warning but doesn't fail."""
        forecaster = TimesFMForecaster()
        result = await forecaster.forecast(short_daily_data)

        assert len(result["dates"]) == 30
        assert result["context_days"] == 30

    @pytest.mark.asyncio
    async def test_forecast_dates_are_sequential(self, sample_daily_data):
        """Forecast dates should be consecutive days after last historical date."""
        forecaster = TimesFMForecaster()
        result = await forecaster.forecast(sample_daily_data)

        last_hist = pd.to_datetime(sample_daily_data["date"]).max()
        fc_dates = pd.to_datetime(result["dates"])

        assert fc_dates[0] == last_hist + timedelta(days=1)
        for i in range(1, len(fc_dates)):
            assert fc_dates[i] == fc_dates[i - 1] + timedelta(days=1)

    @pytest.mark.asyncio
    async def test_non_negative_values(self, sample_daily_data):
        """All forecast values should be non-negative."""
        forecaster = TimesFMForecaster()
        result = await forecaster.forecast(sample_daily_data)

        for key in ("mean", "lower_80", "upper_80", "lower_50", "upper_50"):
            assert all(v >= 0 for v in result[key]), f"Negative values in {key}"

    @pytest.mark.asyncio
    async def test_is_loaded(self):
        """Forecaster always reports loaded (statistical is always available)."""
        forecaster = TimesFMForecaster()
        assert forecaster.is_loaded() is True

    @pytest.mark.asyncio
    async def test_engine_name(self):
        """Engine name should be valid."""
        forecaster = TimesFMForecaster()
        assert forecaster.engine_name in ("statistical", "timesfm")
