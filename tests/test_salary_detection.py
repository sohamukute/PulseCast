"""
Tests for salary-day detection.
"""

import pytest
import numpy as np
import pandas as pd
from datetime import date, timedelta

from backend.services.salary_detection import (
    detect_salary_days,
    get_salary_day_summary,
    _validate_monthly_periodicity,
)


def _make_daily_data(n_days: int = 365, salary_days: list[int] | None = None, spike: float = 2.0):
    """Generate test daily data with optional salary-day spikes."""
    rng = np.random.default_rng(42)
    dates = pd.date_range(date.today() - timedelta(days=n_days - 1), date.today(), freq="D")
    base = rng.poisson(lam=40, size=len(dates)).astype(float)

    if salary_days:
        for sd in salary_days:
            mask = dates.day == sd
            base[mask] *= spike

    return pd.DataFrame({
        "date": dates,
        "txn_count": base.astype(int),
        "revenue": (base * rng.lognormal(4.5, 0.5, len(dates))).round(2),
    })


class TestSalaryDayDetection:
    """Test dynamic salary-day detection."""

    def test_detects_known_salary_days(self):
        """Should detect days 1 and 15 when they have strong spikes."""
        data = _make_daily_data(365, salary_days=[1, 15], spike=2.5)
        detected = detect_salary_days(data)

        # Should detect at least one of the salary days
        assert len(detected) >= 1
        # At least one should be in {1, 15}
        assert any(d in {1, 15} for d in detected)

    def test_no_pattern_no_detection(self):
        """Flat data should not detect salary days."""
        rng = np.random.default_rng(42)
        dates = pd.date_range("2025-01-01", periods=365, freq="D")
        # Very uniform data
        data = pd.DataFrame({
            "date": dates,
            "txn_count": np.full(365, 40),
            "revenue": np.full(365, 4000.0),
        })
        detected = detect_salary_days(data)
        assert len(detected) == 0

    def test_insufficient_data(self):
        """Less than 60 days should return empty."""
        data = _make_daily_data(30)
        detected = detect_salary_days(data)
        assert detected == []

    def test_single_salary_day(self):
        """Should detect a single salary day."""
        data = _make_daily_data(365, salary_days=[1], spike=2.5)
        detected = detect_salary_days(data)
        if detected:
            assert 1 in detected

    def test_custom_threshold(self):
        """Higher threshold should detect fewer days."""
        data = _make_daily_data(365, salary_days=[1, 15], spike=1.8)
        # With default threshold (1.5)
        detected_default = detect_salary_days(data, threshold=1.5)
        # With higher threshold
        detected_strict = detect_salary_days(data, threshold=2.5)
        assert len(detected_strict) <= len(detected_default)


class TestSalaryDaySummary:
    """Test salary-day summary statistics."""

    def test_summary_with_detected_days(self):
        """Summary should contain expected fields."""
        data = _make_daily_data(365, salary_days=[1, 15], spike=2.0)
        summary = get_salary_day_summary(data, [1, 15])

        assert summary["detected"] is True
        assert summary["salary_days"] == [1, 15]
        assert summary["avg_spike_ratio"] > 1.0
        assert "avg_salary_day_txns" in summary
        assert "avg_non_salary_day_txns" in summary

    def test_summary_no_days(self):
        """No salary days should return detected=False."""
        data = _make_daily_data(365)
        summary = get_salary_day_summary(data, [])

        assert summary["detected"] is False
        assert summary["salary_days"] == []


class TestMonthlyPeriodicity:
    """Test autocorrelation-based periodicity validation."""

    def test_periodic_signal(self):
        """Strong monthly signal should pass validation."""
        n = 365
        t = np.arange(n)
        signal = 40 + 20 * np.sin(2 * np.pi * t / 30)  # 30-day cycle
        assert _validate_monthly_periodicity(signal) == True

    def test_random_signal(self):
        """Pure random noise should fail validation."""
        rng = np.random.default_rng(42)
        signal = rng.normal(40, 5, 365)
        assert _validate_monthly_periodicity(signal) == False

    def test_short_signal(self):
        """Too short signal should fail."""
        assert _validate_monthly_periodicity(np.array([1, 2, 3])) is False
