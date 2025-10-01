"""
Tests for Fourier seasonal features and holiday indicators.
"""

import math
import pytest
import numpy as np
import pandas as pd
from datetime import date, timedelta

from backend.services.features import (
    build_fourier_features,
    build_holiday_indicators,
    build_salary_day_indicators,
    build_all_covariates,
)


class TestFourierFeatures:
    """Test Fourier seasonal encoding."""

    def test_shape(self):
        """Output should have correct shape and columns."""
        dates = pd.date_range("2025-01-01", periods=30, freq="D")
        result = build_fourier_features(dates)

        assert result.shape == (30, 6)
        expected_cols = {"dow_sin", "dow_cos", "moy_sin", "moy_cos", "wom_sin", "wom_cos"}
        assert set(result.columns) == expected_cols

    def test_value_range(self):
        """All values should be in [-1, 1]."""
        dates = pd.date_range("2025-01-01", periods=365, freq="D")
        result = build_fourier_features(dates)

        for col in result.columns:
            assert result[col].min() >= -1.0 - 1e-10
            assert result[col].max() <= 1.0 + 1e-10

    def test_weekly_periodicity(self):
        """Day-of-week features should repeat every 7 days."""
        dates = pd.date_range("2025-01-06", periods=14, freq="D")  # Start Monday
        result = build_fourier_features(dates)

        # First 7 days should match next 7 days
        for col in ["dow_sin", "dow_cos"]:
            np.testing.assert_array_almost_equal(
                result[col].values[:7],
                result[col].values[7:14],
                decimal=10,
            )

    def test_from_list_of_dates(self):
        """Should accept list of date objects."""
        dates = [date(2025, 1, d) for d in range(1, 8)]
        result = build_fourier_features(dates)
        assert result.shape == (7, 6)

    def test_sin_cos_identity(self):
        """sin²(x) + cos²(x) = 1 for all features."""
        dates = pd.date_range("2025-01-01", periods=100, freq="D")
        result = build_fourier_features(dates)

        for prefix in ["dow", "moy", "wom"]:
            sin_col = f"{prefix}_sin"
            cos_col = f"{prefix}_cos"
            identity = result[sin_col] ** 2 + result[cos_col] ** 2
            np.testing.assert_array_almost_equal(identity.values, np.ones(100), decimal=10)


class TestHolidayIndicators:
    """Test holiday intervention features."""

    def test_basic_indicators(self):
        """Holiday on a specific date should be flagged."""
        dates = pd.date_range("2025-03-12", periods=10, freq="D")
        festivals = {
            "2025-03-14": {"name": "Holi", "impact_category": "high", "impact_multiplier": 2.5}
        }

        result = build_holiday_indicators(dates, festivals)

        assert result.shape[0] == 10
        assert "is_holiday" in result.columns
        assert "is_pre_holiday" in result.columns
        assert "is_post_holiday" in result.columns
        assert "holiday_multiplier" in result.columns

        # March 14 (index 2) should be flagged
        assert result.loc[2, "is_holiday"] == 1.0
        assert result.loc[2, "holiday_multiplier"] == 2.5

    def test_pre_holiday_ramp(self):
        """Pre-holiday days should have increasing ramp."""
        dates = pd.date_range("2025-03-09", periods=10, freq="D")
        festivals = {
            "2025-03-14": {"name": "Holi", "impact_category": "high", "impact_multiplier": 2.5}
        }

        result = build_holiday_indicators(dates, festivals, pre_window=5)

        # Days before Holi should show pre-holiday ramp
        # Mar 9=idx0, Mar 10=idx1, ..., Mar 14=idx5
        assert result.loc[5, "is_holiday"] == 1.0
        # Pre-holiday should be > 0 for days 0-4
        for i in range(1, 5):
            assert result.loc[i, "is_pre_holiday"] > 0

        # Ramp should increase as we approach the festival
        assert result.loc[4, "is_pre_holiday"] > result.loc[3, "is_pre_holiday"]

    def test_post_holiday_decay(self):
        """Post-holiday days should show decay."""
        dates = pd.date_range("2025-03-14", periods=7, freq="D")
        festivals = {
            "2025-03-14": {"name": "Holi", "impact_category": "high", "impact_multiplier": 2.5}
        }

        result = build_holiday_indicators(dates, festivals, post_window=3)

        # Day 0 = Holi
        assert result.loc[0, "is_holiday"] == 1.0
        # Days 1-3 should show post-holiday decay
        assert result.loc[1, "is_post_holiday"] > 0
        assert result.loc[1, "is_post_holiday"] > result.loc[2, "is_post_holiday"]

    def test_no_festivals(self):
        """Empty festivals should produce all-1.0 multipliers."""
        dates = pd.date_range("2025-01-01", periods=10, freq="D")
        result = build_holiday_indicators(dates, {})

        assert (result["is_holiday"] == 0).all()
        assert (result["holiday_multiplier"] == 1.0).all()


class TestSalaryDayIndicators:
    """Test salary-day indicator features."""

    def test_basic_salary_days(self):
        """Salary days should be flagged correctly."""
        dates = pd.date_range("2025-01-01", periods=31, freq="D")
        result = build_salary_day_indicators(dates, detected_salary_days=[1, 15])

        assert result.loc[0, "is_salary_day"] == 1.0   # Jan 1
        assert result.loc[14, "is_salary_day"] == 1.0  # Jan 15
        assert result.loc[5, "is_salary_day"] == 0.0   # Jan 6

    def test_salary_proximity(self):
        """Days near salary should have proximity > 0."""
        dates = pd.date_range("2025-01-01", periods=31, freq="D")
        result = build_salary_day_indicators(dates, detected_salary_days=[15])

        # Jan 14 (idx 13) should have proximity > 0
        assert result.loc[13, "salary_proximity"] > 0
        # Jan 10 (idx 9) should have 0 proximity (too far)
        assert result.loc[9, "salary_proximity"] == 0

    def test_no_salary_days(self):
        """No detected salary days should produce all zeros."""
        dates = pd.date_range("2025-01-01", periods=10, freq="D")
        result = build_salary_day_indicators(dates, detected_salary_days=[])

        assert (result["is_salary_day"] == 0).all()
        assert (result["salary_proximity"] == 0).all()


class TestBuildAllCovariates:
    """Test combined covariate builder."""

    def test_all_features_combined(self):
        """Should combine all feature groups."""
        dates = pd.date_range("2025-01-01", periods=30, freq="D")
        festivals = {
            "2025-01-15": {"name": "Pongal", "impact_category": "high", "impact_multiplier": 2.5}
        }

        result = build_all_covariates(dates, festival_dates=festivals, salary_days=[1, 15])

        # Should have Fourier (6) + Holiday (4) + Salary (2) = 12 columns
        assert result.shape == (30, 12)
        assert "dow_sin" in result.columns
        assert "is_holiday" in result.columns
        assert "is_salary_day" in result.columns
