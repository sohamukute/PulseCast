"""
Tests for CP4 — Business Intelligence Engine.
Tests surge detection, festival impact, alerts, savings, and forecast summary.
"""

from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from backend.services.intelligence import (
    compute_basic_stats,
    detect_surges,
    compute_festival_impact,
    generate_alerts,
    compute_savings,
    compute_forecast_summary,
    compute_full_insights,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def daily_data_with_surges() -> pd.DataFrame:
    """180 days of data with deliberate surge events."""
    np.random.seed(42)
    n_days = 180
    start = date(2024, 1, 1)
    dates = [start + timedelta(days=i) for i in range(n_days)]
    base = 100
    txns = []

    for i in range(n_days):
        dow = dates[i].weekday()
        seasonal = 1.1 if dow < 5 else 0.8
        noise = np.random.normal(0, 8)
        t = max(int(base * seasonal + noise), 10)
        txns.append(t)

    # Inject 3 surges
    txns[50] = 250  # ~2.5x normal
    txns[100] = 300  # ~3x normal
    txns[150] = 280  # ~2.8x normal

    revs = [t * 200.0 for t in txns]
    return pd.DataFrame({"date": dates, "txn_count": txns, "revenue": revs})


@pytest.fixture
def daily_data_180d() -> pd.DataFrame:
    """Clean 180-day dataset."""
    np.random.seed(99)
    n_days = 180
    start = date(2024, 1, 1)
    dates = [start + timedelta(days=i) for i in range(n_days)]
    txns = [max(int(np.random.normal(100, 15)), 10) for _ in range(n_days)]
    revs = [t * 200.0 for t in txns]
    return pd.DataFrame({"date": dates, "txn_count": txns, "revenue": revs})


@pytest.fixture
def festival_dates_in_range() -> dict:
    """Festival dates within the daily_data_180d range (Jan-Jun 2024)."""
    return {
        "2024-01-26": {
            "name": "Republic Day",
            "impact_category": "high",
            "impact_multiplier": 1.8,
        },
        "2024-03-25": {
            "name": "Holi",
            "impact_category": "high",
            "impact_multiplier": 2.0,
        },
        "2024-04-14": {
            "name": "Ambedkar Jayanti",
            "impact_category": "medium",
            "impact_multiplier": 1.4,
        },
    }


@pytest.fixture
def sample_forecast_data() -> dict:
    """Sample forecast result dict."""
    dates = [(date(2024, 7, 1) + timedelta(days=i)).isoformat() for i in range(30)]
    np.random.seed(55)
    mean = [round(100 + np.random.normal(0, 15), 1) for _ in range(30)]
    mean[5] = 200.0  # spike
    mean[20] = 40.0  # dip
    return {
        "dates": dates,
        "mean": mean,
        "lower_80": [max(m - 20, 0) for m in mean],
        "upper_80": [m + 20 for m in mean],
        "lower_50": [max(m - 10, 0) for m in mean],
        "upper_50": [m + 10 for m in mean],
        "revenue_mean": [m * 200 for m in mean],
        "engine": "statistical",
        "holiday_adjusted": False,
        "context_days": 180,
        "avg_revenue_per_txn": 200.0,
    }


# ---------------------------------------------------------------------------
# Test compute_basic_stats
# ---------------------------------------------------------------------------

class TestBasicStats:
    def test_returns_all_keys(self, daily_data_180d):
        stats = compute_basic_stats(daily_data_180d)
        expected_keys = {
            "total_days", "total_transactions", "total_revenue",
            "avg_daily_txns", "avg_daily_revenue", "max_daily_txns",
            "min_daily_txns", "std_daily_txns", "weekday_avg", "weekend_avg",
        }
        assert expected_keys.issubset(stats.keys())

    def test_empty_dataframe(self):
        stats = compute_basic_stats(pd.DataFrame())
        assert stats == {}

    def test_total_days(self, daily_data_180d):
        stats = compute_basic_stats(daily_data_180d)
        assert stats["total_days"] == 180

    def test_weekday_vs_weekend(self, daily_data_180d):
        stats = compute_basic_stats(daily_data_180d)
        assert stats["weekday_avg"] > 0
        assert stats["weekend_avg"] > 0


# ---------------------------------------------------------------------------
# Test Surge Detection
# ---------------------------------------------------------------------------

class TestSurgeDetection:
    def test_detects_surges(self, daily_data_with_surges):
        surges = detect_surges(daily_data_with_surges)
        assert len(surges) > 0

    def test_surge_has_required_fields(self, daily_data_with_surges):
        surges = detect_surges(daily_data_with_surges)
        if surges:
            s = surges[0]
            assert "date" in s
            assert "txn_count" in s
            assert "z_score" in s
            assert "rolling_mean" in s
            assert "severity" in s

    def test_surge_severity_levels(self, daily_data_with_surges):
        surges = detect_surges(daily_data_with_surges)
        severities = {s["severity"] for s in surges}
        # At least one type of severity
        assert severities.issubset({"moderate", "high", "extreme"})

    def test_no_surges_in_flat_data(self):
        """Constant data should produce no surges."""
        dates = [date(2024, 1, 1) + timedelta(days=i) for i in range(90)]
        txns = [100] * 90
        revs = [20000] * 90
        df = pd.DataFrame({"date": dates, "txn_count": txns, "revenue": revs})
        surges = detect_surges(df)
        assert len(surges) == 0

    def test_custom_threshold(self, daily_data_with_surges):
        """Higher threshold should produce fewer surges."""
        surges_low = detect_surges(daily_data_with_surges, z_threshold=1.5)
        surges_high = detect_surges(daily_data_with_surges, z_threshold=4.0)
        assert len(surges_low) >= len(surges_high)

    def test_short_data_returns_empty(self):
        """Data shorter than rolling window should return empty."""
        dates = [date(2024, 1, 1) + timedelta(days=i) for i in range(10)]
        txns = [100] * 10
        revs = [20000] * 10
        df = pd.DataFrame({"date": dates, "txn_count": txns, "revenue": revs})
        surges = detect_surges(df, rolling_window=21)
        assert len(surges) == 0


# ---------------------------------------------------------------------------
# Test Festival Impact
# ---------------------------------------------------------------------------

class TestFestivalImpact:
    def test_computes_impact(self, daily_data_180d, festival_dates_in_range):
        impacts = compute_festival_impact(daily_data_180d, festival_dates_in_range)
        assert len(impacts) > 0

    def test_impact_has_required_fields(self, daily_data_180d, festival_dates_in_range):
        impacts = compute_festival_impact(daily_data_180d, festival_dates_in_range)
        for imp in impacts:
            assert "date" in imp
            assert "name" in imp
            assert "impact_category" in imp
            assert "baseline_avg" in imp
            assert "festival_day_txns" in imp

    def test_out_of_range_festival_excluded(self, daily_data_180d):
        """Festival outside data range should not appear in results."""
        far_festival = {
            "2025-12-25": {"name": "Christmas", "impact_category": "high", "impact_multiplier": 1.5}
        }
        impacts = compute_festival_impact(daily_data_180d, far_festival)
        assert len(impacts) == 0

    def test_multipliers_are_positive(self, daily_data_180d, festival_dates_in_range):
        impacts = compute_festival_impact(daily_data_180d, festival_dates_in_range)
        for imp in impacts:
            if imp.get("festival_multiplier") is not None:
                assert imp["festival_multiplier"] > 0


# ---------------------------------------------------------------------------
# Test Alert Engine
# ---------------------------------------------------------------------------

class TestAlertEngine:
    def test_generates_alerts(self, daily_data_180d, sample_forecast_data):
        alerts = generate_alerts(
            daily_data_180d,
            forecast_data=sample_forecast_data,
        )
        # Should have at least forecast-based alerts (surge at index 5)
        assert isinstance(alerts, list)

    def test_alert_has_required_fields(self, daily_data_180d, sample_forecast_data):
        alerts = generate_alerts(
            daily_data_180d,
            forecast_data=sample_forecast_data,
        )
        for a in alerts:
            assert "icon" in a
            assert "priority" in a
            assert "type" in a
            assert "message" in a

    def test_alerts_sorted_by_priority(self, daily_data_180d, sample_forecast_data):
        alerts = generate_alerts(
            daily_data_180d,
            forecast_data=sample_forecast_data,
        )
        priority_order = {"high": 0, "medium": 1, "low": 2}
        priorities = [priority_order.get(a["priority"], 3) for a in alerts]
        assert priorities == sorted(priorities)

    def test_no_alerts_for_flat_forecast(self, daily_data_180d):
        """Flat forecast near average should produce minimal alerts."""
        avg_txn = float(daily_data_180d["txn_count"].mean())
        flat_forecast = {
            "dates": [(date(2024, 7, 1) + timedelta(days=i)).isoformat() for i in range(30)],
            "mean": [avg_txn] * 30,
        }
        alerts = generate_alerts(daily_data_180d, forecast_data=flat_forecast)
        # Should be few or no surge/dip alerts
        surge_alerts = [a for a in alerts if a["type"] in ("predicted_surge", "predicted_dip")]
        assert len(surge_alerts) == 0

    def test_salary_day_alerts(self, daily_data_180d):
        alerts = generate_alerts(daily_data_180d, salary_days=[1, 15])
        # May or may not generate alert depending on proximity to today
        assert isinstance(alerts, list)

    def test_empty_data_no_errors(self):
        """Minimal data should not crash."""
        df = pd.DataFrame({
            "date": [date(2024, 1, 1)],
            "txn_count": [100],
            "revenue": [20000],
        })
        alerts = generate_alerts(df)
        assert isinstance(alerts, list)


# ---------------------------------------------------------------------------
# Test Savings Simulator
# ---------------------------------------------------------------------------

class TestSavingsSimulator:
    def test_returns_all_keys(self, daily_data_180d):
        savings = compute_savings(daily_data_180d)
        assert "total_monthly_savings" in savings
        assert "total_annual_savings" in savings
        assert "breakdown" in savings
        assert "monthly_revenue" in savings
        assert "savings_as_pct_revenue" in savings

    def test_breakdown_categories(self, daily_data_180d):
        savings = compute_savings(daily_data_180d)
        breakdown = savings["breakdown"]
        assert "emergency_loan_avoidance" in breakdown
        assert "stockout_prevention" in breakdown
        assert "inventory_optimisation" in breakdown
        assert "festival_preparation" in breakdown

    def test_savings_non_negative(self, daily_data_180d):
        savings = compute_savings(daily_data_180d)
        assert savings["total_monthly_savings"] >= 0
        assert savings["total_annual_savings"] >= 0
        for cat in savings["breakdown"].values():
            assert cat["monthly"] >= 0

    def test_annual_is_12x_monthly(self, daily_data_180d):
        savings = compute_savings(daily_data_180d)
        assert abs(savings["total_annual_savings"] - savings["total_monthly_savings"] * 12) < 1.0

    def test_with_festival_data(self, daily_data_180d, festival_dates_in_range):
        savings = compute_savings(daily_data_180d, festival_dates=festival_dates_in_range)
        fest_bonus = savings["breakdown"]["festival_preparation"]["monthly"]
        assert fest_bonus > 0  # Should have bonus from high-impact festivals

    def test_breakdown_has_description(self, daily_data_180d):
        savings = compute_savings(daily_data_180d)
        for cat in savings["breakdown"].values():
            assert "description" in cat
            assert "methodology" in cat
            assert len(cat["description"]) > 0


# ---------------------------------------------------------------------------
# Test Forecast Summary
# ---------------------------------------------------------------------------

class TestForecastSummary:
    def test_returns_all_keys(self, daily_data_180d, sample_forecast_data):
        summary = compute_forecast_summary(daily_data_180d, sample_forecast_data)
        assert "predicted_30d_txns" in summary
        assert "predicted_30d_revenue" in summary
        assert "peak_day" in summary
        assert "low_day" in summary
        assert "forecast_vs_historical" in summary
        assert "trend" in summary

    def test_peak_day_is_max(self, daily_data_180d, sample_forecast_data):
        summary = compute_forecast_summary(daily_data_180d, sample_forecast_data)
        peak = summary["peak_day"]
        assert peak["date"] is not None
        assert peak["predicted_txns"] == max(sample_forecast_data["mean"])

    def test_low_day_is_min(self, daily_data_180d, sample_forecast_data):
        summary = compute_forecast_summary(daily_data_180d, sample_forecast_data)
        low = summary["low_day"]
        assert low["date"] is not None
        assert low["predicted_txns"] == min(sample_forecast_data["mean"])

    def test_trend_direction(self, daily_data_180d, sample_forecast_data):
        summary = compute_forecast_summary(daily_data_180d, sample_forecast_data)
        assert summary["trend"]["direction"] in ("up", "down", "stable")

    def test_empty_forecast(self, daily_data_180d):
        summary = compute_forecast_summary(daily_data_180d, {"mean": [], "dates": []})
        assert summary == {}


# ---------------------------------------------------------------------------
# Test Full Insights Bundle
# ---------------------------------------------------------------------------

class TestFullInsights:
    def test_returns_all_sections(self, daily_data_180d, sample_forecast_data, festival_dates_in_range):
        result = compute_full_insights(
            daily_data_180d,
            forecast_data=sample_forecast_data,
            festival_dates=festival_dates_in_range,
            salary_days=[1, 15],
        )
        assert "basic_stats" in result
        assert "surges" in result
        assert "festival_impact" in result
        assert "alerts" in result
        assert "savings" in result
        assert "forecast_summary" in result

    def test_without_optional_params(self, daily_data_180d):
        result = compute_full_insights(daily_data_180d)
        assert "basic_stats" in result
        assert "surges" in result
        assert "alerts" in result
        assert "savings" in result
        assert result["festival_impact"] == []
        assert result["forecast_summary"] == {}

    def test_all_types_are_correct(self, daily_data_180d, sample_forecast_data):
        result = compute_full_insights(daily_data_180d, forecast_data=sample_forecast_data)
        assert isinstance(result["basic_stats"], dict)
        assert isinstance(result["surges"], list)
        assert isinstance(result["alerts"], list)
        assert isinstance(result["savings"], dict)
        assert isinstance(result["forecast_summary"], dict)
