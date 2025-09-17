"""
NPCI-Calibrated Synthetic Data Generator.

Generates realistic kirana/merchant UPI transaction data using:
  - NPCI real statistics for calibration (avg daily P2M, seasonal trends)
  - Poisson process for txn_count
  - Log-normal distribution for individual transaction amounts
  - Weekly cycle: weekday ~1.3× weekend (from NPCI data)
  - Festival spikes: fetched dynamically from festival API
  - Salary-day spikes: configurable defaults, discoverable from data
  - Gaussian + random walk noise for realistic variance
  - Secular growth trend matching India UPI adoption curve

References:
  - NPCI UPI Statistics (Kaggle dataset, Apr 2016–Aug 2025)
  - Monthly P2M volumes from official NPCI bulletins
"""

from __future__ import annotations

import logging
import math
from datetime import date, timedelta
from typing import Any

import numpy as np
import pandas as pd

from backend.config import get_settings
from backend.services.festival_api import get_festival_service

logger = logging.getLogger("pulsecast.synthetic")


# ── NPCI-calibrated merchant profiles ────────────────────────────────
# These are statistical parameters derived from NPCI aggregate data,
# scaled down to individual merchant level.
# NOT hardcoded transaction data — these are distribution parameters.

_MERCHANT_PROFILES: dict[str, dict[str, Any]] = {
    "kirana": {
        "description": "Neighborhood grocery / general store",
        "avg_daily_txns": 45,          # Poisson lambda
        "txn_amount_mu": 4.5,          # log-normal mu (₹ ~90 median)
        "txn_amount_sigma": 0.8,       # log-normal sigma
        "weekday_multiplier": 1.25,    # weekday vs weekend ratio
        "weekend_multiplier": 0.80,
        "growth_rate_monthly": 0.008,  # ~10% annual growth (UPI adoption)
        "salary_days": [1, 15],        # default, overridden by detection
    },
    "restaurant": {
        "description": "Small restaurant / food stall",
        "avg_daily_txns": 65,
        "txn_amount_mu": 5.0,          # ₹ ~150 median
        "txn_amount_sigma": 0.7,
        "weekday_multiplier": 0.95,
        "weekend_multiplier": 1.30,    # higher weekend dining
        "growth_rate_monthly": 0.010,
        "salary_days": [1, 15],
    },
    "pharmacy": {
        "description": "Medical store / pharmacy",
        "avg_daily_txns": 35,
        "txn_amount_mu": 5.2,          # ₹ ~180 median
        "txn_amount_sigma": 0.9,
        "weekday_multiplier": 1.15,
        "weekend_multiplier": 0.90,
        "growth_rate_monthly": 0.006,
        "salary_days": [1],
    },
    "general": {
        "description": "Generic small merchant",
        "avg_daily_txns": 40,
        "txn_amount_mu": 4.8,          # ₹ ~120 median
        "txn_amount_sigma": 0.85,
        "weekday_multiplier": 1.15,
        "weekend_multiplier": 0.90,
        "growth_rate_monthly": 0.008,
        "salary_days": [1, 15],
    },
}


class SyntheticGenerator:
    """Generates NPCI-calibrated synthetic merchant data."""

    def __init__(self, seed: int | None = None):
        self._rng = np.random.default_rng(seed)

    async def generate(
        self,
        merchant_type: str = "kirana",
        n_days: int = 365,
        end_date: date | None = None,
    ) -> pd.DataFrame:
        """
        Generate synthetic daily data for a merchant.

        Returns DataFrame with columns: date, txn_count, revenue
        """
        profile = _MERCHANT_PROFILES.get(merchant_type, _MERCHANT_PROFILES["general"])
        end_date = end_date or date.today()
        start_date = end_date - timedelta(days=n_days - 1)

        dates = pd.date_range(start_date, end_date, freq="D")
        n = len(dates)

        # ── 1. Base transaction count (Poisson) ───────────────────────
        base_lambda = profile["avg_daily_txns"]
        txn_counts = self._rng.poisson(lam=base_lambda, size=n).astype(float)

        # ── 2. Secular growth trend ──────────────────────────────────
        growth = profile["growth_rate_monthly"]
        months_from_start = np.arange(n) / 30.0
        growth_factor = 1.0 + growth * months_from_start
        txn_counts *= growth_factor

        # ── 3. Weekly seasonality ────────────────────────────────────
        dow = dates.dayofweek  # 0=Mon, 6=Sun
        weekly_mult = np.where(
            dow < 5,
            profile["weekday_multiplier"],
            profile["weekend_multiplier"],
        )
        txn_counts *= weekly_mult

        # ── 4. Monthly seasonality (salary-day spikes) ───────────────
        salary_days = profile["salary_days"]
        dom = dates.day
        for sd in salary_days:
            # Sharp spike on salary day, mild bump ±1 day
            salary_mask = (dom == sd)
            salary_adj = (dom == sd - 1) | (dom == sd + 1)
            txn_counts[salary_mask] *= 1.7
            txn_counts[salary_adj] *= 1.25

        # ── 5. Festival spikes (dynamic from API) ────────────────────
        festival_svc = get_festival_service()
        years = list(set(d.year for d in dates))

        festival_dates_map: dict[str, dict] = {}
        for year in years:
            try:
                year_festivals = await festival_svc.get_festival_dates(year)
                festival_dates_map.update(year_festivals)
            except Exception as exc:
                logger.warning("Could not fetch festivals for %d: %s", year, exc)

        if festival_dates_map:
            for i, dt in enumerate(dates):
                d_str = dt.strftime("%Y-%m-%d")

                # Check festival day
                if d_str in festival_dates_map:
                    mult = festival_dates_map[d_str].get("impact_multiplier", 1.5)
                    txn_counts[i] *= mult

                # Pre-festival ramp (5 days before)
                for offset in range(1, 6):
                    check = (dt - timedelta(days=offset)).strftime("%Y-%m-%d")
                    if check in festival_dates_map:
                        info = festival_dates_map[check]
                        if info.get("impact_category") in ("high", "medium"):
                            ramp = 1.0 + (info.get("impact_multiplier", 1.5) - 1.0) * math.exp(-offset / 2.5)
                            txn_counts[i] = max(txn_counts[i], txn_counts[i] * ramp)
                            break

                # Post-festival dip (3 days after)
                for offset in range(1, 4):
                    check = (dt + timedelta(days=offset)).strftime("%Y-%m-%d")
                    if check in festival_dates_map:
                        info = festival_dates_map[check]
                        if info.get("impact_category") == "high":
                            dip = 0.85  # Post-festival slowdown
                            txn_counts[i] *= dip
                            break

            logger.info("Applied %d festival dates to synthetic data", len(festival_dates_map))
        else:
            logger.warning("No festival data available — generating without festival spikes")

        # ── 6. Random walk + noise ───────────────────────────────────
        # Adds realistic day-to-day correlation
        random_walk = np.cumsum(self._rng.normal(0, 0.01, n))
        random_walk = random_walk - random_walk.mean()  # Center around 0
        txn_counts *= (1.0 + random_walk)

        # Gaussian noise
        noise = self._rng.normal(1.0, 0.08, n)
        txn_counts *= noise

        # ── 7. Floor and round ───────────────────────────────────────
        txn_counts = np.maximum(txn_counts, 1).round().astype(int)

        # ── 8. Generate revenue from txn_count ───────────────────────
        # Each transaction amount follows log-normal distribution
        revenue = np.zeros(n)
        mu = profile["txn_amount_mu"]
        sigma = profile["txn_amount_sigma"]

        for i in range(n):
            if txn_counts[i] > 0:
                amounts = self._rng.lognormal(mean=mu, sigma=sigma, size=int(txn_counts[i]))
                revenue[i] = amounts.sum()

        revenue = np.round(revenue, 2)

        # ── Build DataFrame ──────────────────────────────────────────
        daily = pd.DataFrame({
            "date": dates,
            "txn_count": txn_counts,
            "revenue": revenue,
        })

        logger.info(
            "Generated %d days of synthetic %s data: avg_txns=%.1f, avg_rev=₹%.0f",
            n, merchant_type, daily["txn_count"].mean(), daily["revenue"].mean(),
        )

        return daily


def get_available_profiles() -> dict[str, str]:
    """Return available merchant profiles."""
    return {k: v["description"] for k, v in _MERCHANT_PROFILES.items()}
