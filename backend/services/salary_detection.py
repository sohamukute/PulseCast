"""
Dynamic Salary-Day Detection — auto-detect recurring monthly spikes.

Strategy:
1. Compute day-of-month histogram from historical daily txn_count
2. Use autocorrelation at ~30-day lag to validate monthly periodicity
3. Detect peak days per month that exceed threshold × baseline
4. Return detected salary days (typically 1st, 15th, or similar)

Zero hardcoded dates — works for any merchant's unique payday pattern.
"""

from __future__ import annotations

import logging
from collections import Counter

import numpy as np
import pandas as pd

from backend.config import get_settings

logger = logging.getLogger("pulsecast.salary_detection")


def detect_salary_days(
    daily_data: pd.DataFrame,
    threshold: float | None = None,
    min_occurrences: int = 3,
) -> list[int]:
    """
    Detect salary-day spikes from historical daily data.

    Args:
        daily_data: DataFrame with columns [date, txn_count]
        threshold: multiplier over baseline to qualify as salary spike
                  (default from config: 1.5)
        min_occurrences: minimum number of months a day must spike to be considered

    Returns:
        List of day-of-month values (1-31) detected as salary days. 
        Empty list if no clear pattern found.
    """
    settings = get_settings()
    threshold = threshold or settings.salary_spike_threshold

    if daily_data.empty or len(daily_data) < 60:
        logger.info("Insufficient data for salary detection (need >= 60 days)")
        return []

    df = daily_data.copy()
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values("date").reset_index(drop=True)

    # Compute 28-day rolling median as baseline (robust to outliers)
    df["baseline"] = df["txn_count"].rolling(window=28, min_periods=14, center=True).median()
    df["baseline"] = df["baseline"].ffill().bfill()

    # Avoid division by zero
    df["baseline"] = df["baseline"].clip(lower=1.0)

    # Compute spike ratio
    df["spike_ratio"] = df["txn_count"] / df["baseline"]

    # Find days exceeding threshold
    spike_days = df[df["spike_ratio"] >= threshold].copy()
    if spike_days.empty:
        logger.info("No spikes above threshold %.1fx found", threshold)
        return []

    # Count occurrences by day-of-month
    spike_days["dom"] = spike_days["date"].dt.day
    dom_counts = Counter(spike_days["dom"].values)

    # Filter: must occur in at least min_occurrences separate months
    spike_days["month_key"] = spike_days["date"].dt.to_period("M")
    monthly_dom_counts: dict[int, int] = {}
    for dom, group in spike_days.groupby("dom"):
        n_months = group["month_key"].nunique()
        monthly_dom_counts[dom] = n_months

    candidates = [
        dom for dom, n_months in monthly_dom_counts.items()
        if n_months >= min_occurrences
    ]

    if not candidates:
        logger.info("No recurring salary-day pattern found (min_occurrences=%d)", min_occurrences)
        return []

    # Rank by frequency and pick top candidates (max 3)
    candidates.sort(key=lambda d: monthly_dom_counts[d], reverse=True)
    salary_days = candidates[:3]

    # Validate with autocorrelation at lag ~30
    if _validate_monthly_periodicity(df["txn_count"].values):
        logger.info("Monthly periodicity confirmed. Detected salary days: %s", salary_days)
    else:
        logger.info("Weak monthly periodicity. Detected salary days (tentative): %s", salary_days)

    return sorted(salary_days)


def _validate_monthly_periodicity(series: np.ndarray, lag: int = 30) -> bool:
    """
    Check if the series has significant autocorrelation at ~30-day lag.
    Returns True if ACF at lag 28-32 exceeds significance threshold.
    """
    n = len(series)
    if n < lag * 2:
        return False

    # Normalize
    series = series.astype(float)
    mean = np.mean(series)
    std = np.std(series)
    if std < 1e-6:
        return False

    normalized = (series - mean) / std

    # Compute ACF for lags 28-32
    best_acf = 0.0
    for test_lag in range(28, 33):
        if test_lag >= n:
            continue
        acf = np.mean(normalized[:n - test_lag] * normalized[test_lag:])
        best_acf = max(best_acf, acf)

    # Significance: 1.96 / sqrt(n)
    significance = 1.96 / np.sqrt(n)
    return best_acf > significance


def get_salary_day_summary(
    daily_data: pd.DataFrame,
    salary_days: list[int],
) -> dict:
    """
    Compute summary stats for detected salary days vs non-salary days.
    """
    if not salary_days or daily_data.empty:
        return {"detected": False, "salary_days": [], "avg_spike_ratio": 0}

    df = daily_data.copy()
    df["date"] = pd.to_datetime(df["date"])
    df["dom"] = df["date"].dt.day
    df["is_salary"] = df["dom"].isin(salary_days)

    salary_avg = df.loc[df["is_salary"], "txn_count"].mean()
    non_salary_avg = df.loc[~df["is_salary"], "txn_count"].mean()
    ratio = salary_avg / non_salary_avg if non_salary_avg > 0 else 1.0

    return {
        "detected": True,
        "salary_days": salary_days,
        "avg_salary_day_txns": round(float(salary_avg), 1),
        "avg_non_salary_day_txns": round(float(non_salary_avg), 1),
        "avg_spike_ratio": round(float(ratio), 2),
    }
