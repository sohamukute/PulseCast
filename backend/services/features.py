"""
Fourier Seasonal Features + Holiday Intervention Indicators.

Research-backed:
  - Fourier encoding: cyclical day-of-week, month-of-year, week-of-month
    (standard approach from Prophet / N-BEATS)
  - Holiday intervention: binary indicators + exponential decay windows
    (from SARIMAX intervention analysis, JDMDC 2024)
"""

from __future__ import annotations

import logging
import math
from datetime import date, timedelta

import numpy as np
import pandas as pd

from backend.config import get_settings

logger = logging.getLogger("pulsecast.features")


def build_fourier_features(dates: pd.Series | list[date]) -> pd.DataFrame:
    """
    Build cyclical Fourier features for each date.

    Returns DataFrame with columns:
        dow_sin, dow_cos — day of week
        moy_sin, moy_cos — month of year
        wom_sin, wom_cos — week of month (captures salary cycles)
    """
    if isinstance(dates, list):
        dates = pd.Series(dates)

    dates = pd.to_datetime(pd.Series(dates)).reset_index(drop=True)

    dow = dates.dt.dayofweek  # 0=Monday, 6=Sunday
    moy = dates.dt.month  # 1-12
    dom = dates.dt.day
    wom = (dom - 1) // 7  # 0-4

    features = pd.DataFrame({
        "dow_sin": np.sin(2 * math.pi * dow / 7),
        "dow_cos": np.cos(2 * math.pi * dow / 7),
        "moy_sin": np.sin(2 * math.pi * moy / 12),
        "moy_cos": np.cos(2 * math.pi * moy / 12),
        "wom_sin": np.sin(2 * math.pi * wom / 4),
        "wom_cos": np.cos(2 * math.pi * wom / 4),
    })

    return features.reset_index(drop=True)


def build_holiday_indicators(
    dates: pd.Series | list[date],
    festival_dates: dict[str, dict],
    pre_window: int | None = None,
    post_window: int | None = None,
) -> pd.DataFrame:
    """
    Build holiday intervention features.

    Args:
        dates: Series of dates
        festival_dates: {ISO_date_str: {name, impact_category, impact_multiplier}}
        pre_window: days before festival for ramp-up (default from config)
        post_window: days after festival for decay (default from config)

    Returns DataFrame with columns:
        is_holiday — 1 if date is a festival day
        is_pre_holiday — exponential ramp-up (0 to 1 as festival approaches)
        is_post_holiday — exponential decay (1 to 0 after festival)
        holiday_multiplier — estimated impact multiplier (1.0 = no effect)
    """
    settings = get_settings()
    pre_window = pre_window or settings.pre_holiday_window
    post_window = post_window or settings.post_holiday_window

    if isinstance(dates, list):
        dates = pd.Series(dates)

    dates = pd.to_datetime(dates)

    n = len(dates)
    is_holiday = np.zeros(n, dtype=float)
    is_pre_holiday = np.zeros(n, dtype=float)
    is_post_holiday = np.zeros(n, dtype=float)
    holiday_multiplier = np.ones(n, dtype=float)

    # Parse festival dates
    festival_list: list[tuple[date, dict]] = []
    for d_str, info in festival_dates.items():
        try:
            d = pd.Timestamp(d_str).date()
            festival_list.append((d, info))
        except Exception:
            continue

    for i, dt in enumerate(dates):
        dt_date = dt.date()

        for fest_date, fest_info in festival_list:
            days_diff = (dt_date - fest_date).days

            if days_diff == 0:
                # On the festival day
                is_holiday[i] = 1.0
                mult = fest_info.get("impact_multiplier", 1.5)
                holiday_multiplier[i] = max(holiday_multiplier[i], mult)

            elif -pre_window <= days_diff < 0:
                # Pre-holiday ramp-up: exponential growth approaching festival
                # days_diff is negative, closer to 0 = closer to festival
                decay_factor = math.exp(-abs(days_diff) / (pre_window / 2))
                is_pre_holiday[i] = max(is_pre_holiday[i], decay_factor)
                mult = 1.0 + (fest_info.get("impact_multiplier", 1.5) - 1.0) * decay_factor
                holiday_multiplier[i] = max(holiday_multiplier[i], mult)

            elif 0 < days_diff <= post_window:
                # Post-holiday decay: exponential decay after festival
                decay_factor = math.exp(-days_diff / (post_window / 2))
                is_post_holiday[i] = max(is_post_holiday[i], decay_factor)
                mult = 1.0 + (fest_info.get("impact_multiplier", 1.5) - 1.0) * decay_factor * 0.5
                holiday_multiplier[i] = max(holiday_multiplier[i], mult)

    return pd.DataFrame({
        "is_holiday": is_holiday,
        "is_pre_holiday": is_pre_holiday,
        "is_post_holiday": is_post_holiday,
        "holiday_multiplier": holiday_multiplier,
    })


def build_salary_day_indicators(
    dates: pd.Series | list[date],
    detected_salary_days: list[int] | None = None,
) -> pd.DataFrame:
    """
    Build salary-day indicator features.

    Args:
        dates: Series of dates
        detected_salary_days: list of day-of-month values detected as salary days
                             (from salary_day_detection)

    Returns DataFrame with:
        is_salary_day — 1 if date's day-of-month matches a detected salary day
        salary_proximity — exponential proximity to nearest salary day (0 to 1)
    """
    if isinstance(dates, list):
        dates = pd.Series(dates)

    dates = pd.to_datetime(dates)
    n = len(dates)

    if not detected_salary_days:
        return pd.DataFrame({
            "is_salary_day": np.zeros(n),
            "salary_proximity": np.zeros(n),
        })

    is_salary = np.zeros(n, dtype=float)
    proximity = np.zeros(n, dtype=float)

    for i, dt in enumerate(dates):
        dom = dt.day
        min_dist = float("inf")

        for sd in detected_salary_days:
            # Handle month wrapping
            dist = min(abs(dom - sd), abs(dom - sd + 30), abs(dom - sd - 30))
            min_dist = min(min_dist, dist)

            if dom == sd:
                is_salary[i] = 1.0

        # Exponential proximity (within 3-day window)
        if min_dist <= 3:
            proximity[i] = math.exp(-min_dist / 1.5)

    return pd.DataFrame({
        "is_salary_day": is_salary,
        "salary_proximity": proximity,
    })


def build_all_covariates(
    dates: pd.Series | list[date],
    festival_dates: dict[str, dict] | None = None,
    salary_days: list[int] | None = None,
) -> pd.DataFrame:
    """Build all covariate features combined."""
    fourier = build_fourier_features(dates)
    result = fourier.copy()

    if festival_dates:
        holidays = build_holiday_indicators(dates, festival_dates)
        result = pd.concat([result, holidays], axis=1)

    salary = build_salary_day_indicators(dates, salary_days)
    result = pd.concat([result, salary], axis=1)

    return result
