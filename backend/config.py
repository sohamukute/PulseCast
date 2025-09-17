"""
PulseCast Configuration — Pydantic BaseSettings reading from .env
All configurable, no magic numbers in code.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings


_ENV_PATH = Path(__file__).resolve().parent.parent / ".env"


class Settings(BaseSettings):
    # ── External API keys ────────────────────────────────────────────
    calendarific_api_key: str = ""

    # ── TimesFM model ────────────────────────────────────────────────
    timesfm_model_name: str = "google/timesfm-2.0-200m-pytorch"

    # ── Forecasting parameters ───────────────────────────────────────
    forecast_horizon: int = 30
    history_min_days: int = 90
    history_max_days: int = 365

    # ── Cache ────────────────────────────────────────────────────────
    cache_ttl: int = 86400  # 1 day in seconds

    # ── Server ───────────────────────────────────────────────────────
    host: str = "0.0.0.0"
    port: int = 8000
    debug: bool = False

    # ── Country ──────────────────────────────────────────────────────
    country_code: str = "IN"

    # ── Business Intelligence defaults ───────────────────────────────
    emergency_loan_interest_rate: float = 0.36  # 36% APR typical for merchant cash advances
    avg_stockout_loss_per_event: float = 2500.0  # ₹ per stockout event
    salary_spike_threshold: float = 1.5  # multiplier over baseline to detect salary days
    surge_z_threshold: float = 2.0  # z-score threshold for surge detection
    pre_holiday_window: int = 5  # days before festival to start prep
    post_holiday_window: int = 3  # days after festival for decay

    model_config = {
        "env_file": str(_ENV_PATH),
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }


@lru_cache()
def get_settings() -> Settings:
    """Singleton settings instance — cached after first call."""
    return Settings()
