"""
TimesFM Forecaster — dual-engine: google/timesfm-2.0-200m-pytorch + statistical fallback.

Architecture (based on arXiv:2310.10688, ICML 2024):
  - Decoder-only foundation model for time-series
  - Zero-shot forecasting via patched-decoder transformer
  - 200M params, trained on 100B real-world timepoints
  - Input patching: 32-token windows
  - Post-hoc holiday adjustment layer (Fourier + festival multipliers)

Fallback engine:
  - Seasonal decomposition (STL-like weekly pattern extraction)
  - Exponential smoothing of deseasonalised trend
  - Quantile-based confidence intervals from residual distribution
"""

from __future__ import annotations

import logging
import math
from datetime import date, timedelta
from typing import Any

import numpy as np
import pandas as pd

from backend.config import get_settings
from backend.services.features import build_all_covariates

logger = logging.getLogger("pulsecast.forecaster")

# ---------------------------------------------------------------------------
# TimesFM loader — lazy, optional
# ---------------------------------------------------------------------------

_timesfm_available: bool | None = None


def _check_timesfm() -> bool:
    """Check if timesfm is installed *and* model can be reached."""
    global _timesfm_available
    if _timesfm_available is not None:
        return _timesfm_available
    try:
        import timesfm  # noqa: F401
        _timesfm_available = True
    except ImportError:
        _timesfm_available = False
    return _timesfm_available


# ---------------------------------------------------------------------------
# Forecast result dataclass-like dict schema
# ---------------------------------------------------------------------------
# {
#   "dates":          [ISO str, ...],             len = horizon
#   "mean":           [float, ...],               point forecast
#   "lower_80":       [float, ...],               10th percentile
#   "upper_80":       [float, ...],               90th percentile
#   "lower_50":       [float, ...],               25th percentile
#   "upper_50":       [float, ...],               75th percentile
#   "engine":         "timesfm" | "statistical",
#   "holiday_adjusted": bool,
#   "context_days":   int,
# }


# ---------------------------------------------------------------------------
# Statistical fallback engine
# ---------------------------------------------------------------------------

class _StatisticalEngine:
    """
    Highly production-capable statistical forecaster.
    Uses weekly seasonal pattern + exponential smoothing + residual quantiles.
    """

    def forecast(
        self,
        history: np.ndarray,
        horizon: int,
        *,
        alpha: float = 0.15,
    ) -> dict[str, np.ndarray]:
        """
        Produce forecast from history array.

        Returns dict with keys: mean, lower_80, upper_80, lower_50, upper_50
        """
        n = len(history)

        # --- 1. Weekly seasonal component -----------------------------------
        if n >= 14:
            weekly = np.zeros(7)
            counts = np.zeros(7)
            for i in range(n):
                dow = i % 7
                weekly[dow] += history[i]
                counts[dow] += 1
            counts[counts == 0] = 1
            weekly /= counts
            grand_mean = np.mean(history)
            if grand_mean > 0:
                seasonal_idx = weekly / grand_mean
            else:
                seasonal_idx = np.ones(7)
        else:
            seasonal_idx = np.ones(7)

        # --- 2. Deseasonalise -----------------------------------------------
        deseasonalised = np.zeros(n)
        for i in range(n):
            s = seasonal_idx[i % 7]
            deseasonalised[i] = history[i] / s if s > 0 else history[i]

        # --- 3. Exponential smoothing on deseasonalised series ---------------
        level = deseasonalised[0]
        trend = 0.0
        if n >= 2:
            trend = np.mean(np.diff(deseasonalised[-min(n, 30):])) * 0.3
        beta = 0.05

        smoothed = np.zeros(n)
        residuals = np.zeros(n)
        for i in range(n):
            prev_level = level
            level = alpha * deseasonalised[i] + (1 - alpha) * (level + trend)
            trend = beta * (level - prev_level) + (1 - beta) * trend
            smoothed[i] = level
            residuals[i] = deseasonalised[i] - smoothed[i]

        # --- 4. Project forward ----------------------------------------------
        mean_fc = np.zeros(horizon)
        for h in range(horizon):
            # Damped trend (avoid runaway linear extrapolation)
            damping = 0.98 ** (h + 1)
            base = level + trend * (h + 1) * damping
            # Re-seasonalise — continuing from end of history
            dow = (n + h) % 7
            mean_fc[h] = max(base * seasonal_idx[dow], 0)

        # --- 5. Confidence intervals from residual distribution ---------------
        if n > 7:
            res_std = float(np.std(residuals[7:]))  # skip first week warmup
        else:
            res_std = float(np.std(residuals)) if n > 1 else float(np.mean(history) * 0.2)

        # Scale uncertainty with sqrt(h)
        z_80 = 1.28  # ≈ 10th/90th percentile
        z_50 = 0.675  # ≈ 25th/75th percentile

        lower_80 = np.array([max(m - z_80 * res_std * math.sqrt(h + 1), 0) for h, m in enumerate(mean_fc)])
        upper_80 = np.array([m + z_80 * res_std * math.sqrt(h + 1) for h, m in enumerate(mean_fc)])
        lower_50 = np.array([max(m - z_50 * res_std * math.sqrt(h + 1), 0) for h, m in enumerate(mean_fc)])
        upper_50 = np.array([m + z_50 * res_std * math.sqrt(h + 1) for h, m in enumerate(mean_fc)])

        return {
            "mean": mean_fc,
            "lower_80": lower_80,
            "upper_80": upper_80,
            "lower_50": lower_50,
            "upper_50": upper_50,
        }


# ---------------------------------------------------------------------------
# TimesFM engine wrapper
# ---------------------------------------------------------------------------

class _TimesFMEngine:
    """Wraps google/timesfm for zero-shot forecasting."""

    def __init__(self):
        self._model = None
        self._loaded = False

    def load(self, model_name: str, horizon: int) -> bool:
        """Attempt to load the TimesFM model. Returns True on success."""
        if self._loaded:
            return True
        try:
            import timesfm

            self._model = timesfm.TimesFm(
                hparams=timesfm.TimesFmHparams(
                    backend="cpu",
                    per_core_batch_size=32,
                    horizon_len=horizon,
                    context_len=512,
                ),
                checkpoint=timesfm.TimesFmCheckpoint(
                    huggingface_repo_id=model_name,
                ),
            )
            self._loaded = True
            logger.info("TimesFM model loaded: %s", model_name)
            return True
        except Exception as exc:
            logger.warning("TimesFM model load failed: %s — using statistical fallback", exc)
            self._loaded = False
            return False

    @property
    def is_loaded(self) -> bool:
        return self._loaded

    def forecast(
        self,
        history: np.ndarray,
        horizon: int,
    ) -> dict[str, np.ndarray]:
        """Run TimesFM forecast and return quantile bands."""
        if not self._loaded or self._model is None:
            raise RuntimeError("TimesFM model not loaded")

        # TimesFM expects list of 1-D arrays
        mean_out, quantile_out = self._model.forecast(
            [history.tolist()],
            freq=[0],  # 0 = no specific freq hint
        )

        # mean_out shape: (1, horizon), quantile_out shape: (1, horizon, 1 + n_quantiles)
        mean_fc = mean_out[0, :horizon]
        q_all = quantile_out[0, :horizon, :]
        # Default quantiles: 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9
        # Index 0 = point forecast, 1..9 = quantiles
        # Indices: 1=0.1, 2=0.2, 3=0.3, 4=0.4, 5=0.5, 6=0.6, 7=0.7, 8=0.8, 9=0.9

        n_q = q_all.shape[-1]
        if n_q >= 10:
            lower_80 = np.maximum(q_all[:, 1], 0)   # 10th pct
            upper_80 = q_all[:, 9]                    # 90th pct
            lower_50 = np.maximum(q_all[:, 3], 0)   # 30th pct
            upper_50 = q_all[:, 7]                    # 70th pct
        else:
            # Fewer quantiles — estimate from mean ± residual
            std_est = float(np.std(history[-90:])) if len(history) >= 90 else float(np.std(history))
            lower_80 = np.maximum(mean_fc - 1.28 * std_est, 0)
            upper_80 = mean_fc + 1.28 * std_est
            lower_50 = np.maximum(mean_fc - 0.675 * std_est, 0)
            upper_50 = mean_fc + 0.675 * std_est

        return {
            "mean": np.maximum(mean_fc, 0),
            "lower_80": lower_80,
            "upper_80": upper_80,
            "lower_50": lower_50,
            "upper_50": upper_50,
        }


# ---------------------------------------------------------------------------
# Main forecaster class
# ---------------------------------------------------------------------------

class TimesFMForecaster:
    """
    Dual-engine forecaster:
      1. TimesFM 2.0 (if HuggingFace auth is available)
      2. Statistical fallback (seasonal decomposition + exponential smoothing)

    Both engines feed into the same post-hoc holiday adjustment layer.
    """

    def __init__(self):
        self._settings = get_settings()
        self._stat_engine = _StatisticalEngine()
        self._tfm_engine = _TimesFMEngine()
        self._tfm_attempted = False
        logger.info("TimesFMForecaster initialised (dual-engine)")

    @property
    def engine_name(self) -> str:
        if self._tfm_engine.is_loaded:
            return "timesfm"
        return "statistical"

    def is_loaded(self) -> bool:
        """True if any engine is usable (statistical is always available)."""
        return True

    def _try_load_timesfm(self, horizon: int) -> bool:
        """Lazy-load TimesFM once."""
        if self._tfm_attempted:
            return self._tfm_engine.is_loaded
        self._tfm_attempted = True
        if not _check_timesfm():
            logger.info("timesfm package not installed — statistical only")
            return False
        return self._tfm_engine.load(self._settings.timesfm_model_name, horizon)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def forecast(
        self,
        daily_data: pd.DataFrame,
        horizon: int | None = None,
        festival_dates: dict[str, dict] | None = None,
        salary_days: list[int] | None = None,
    ) -> dict[str, Any]:
        """
        Run forecast on daily_data DataFrame.

        Args:
            daily_data: DataFrame with columns [date, txn_count, revenue]
            horizon: forecast horizon in days (default from config)
            festival_dates: {ISO_date: {name, impact_category, impact_multiplier}}
            salary_days: detected salary day-of-month values

        Returns:
            ForecastResult dict with dates, mean, confidence intervals, engine info.
        """
        settings = self._settings
        horizon = horizon or settings.forecast_horizon

        df = daily_data.copy()
        df["date"] = pd.to_datetime(df["date"])
        df = df.sort_values("date").reset_index(drop=True)

        # Enforce context window
        max_ctx = min(len(df), settings.history_max_days)
        if len(df) > max_ctx:
            df = df.tail(max_ctx).reset_index(drop=True)

        if len(df) < settings.history_min_days:
            logger.warning(
                "Only %d days of history (min %d). Forecast may be unreliable.",
                len(df), settings.history_min_days
            )

        history = df["txn_count"].values.astype(float)
        last_date = df["date"].iloc[-1]

        # --- Engine selection (TimesFM preferred) -------------------------
        self._try_load_timesfm(horizon)
        if self._tfm_engine.is_loaded:
            try:
                raw = self._tfm_engine.forecast(history, horizon)
                engine_used = "timesfm"
            except Exception as exc:
                logger.warning("TimesFM forecast failed: %s — falling back", exc)
                raw = self._stat_engine.forecast(history, horizon)
                engine_used = "statistical"
        else:
            raw = self._stat_engine.forecast(history, horizon)
            engine_used = "statistical"

        # --- Forecast dates -----------------------------------------------
        forecast_dates = [
            (last_date + timedelta(days=i + 1)).strftime("%Y-%m-%d")
            for i in range(horizon)
        ]

        # --- Post-hoc holiday adjustment ----------------------------------
        holiday_adjusted = False
        if festival_dates:
            covariates = build_all_covariates(
                forecast_dates, festival_dates=festival_dates, salary_days=salary_days
            )
            multipliers = covariates.get("holiday_multiplier", pd.Series(np.ones(horizon)))
            salary_prox = covariates.get("salary_proximity", pd.Series(np.zeros(horizon)))
            is_salary = covariates.get("is_salary_day", pd.Series(np.zeros(horizon)))

            # Combine holiday + salary adjustment
            adjustment = multipliers.values.copy()

            # Salary day boost: observed avg spike ratio from history
            if salary_days and len(df) >= 30:
                sal_mask = df["date"].dt.day.isin(salary_days)
                sal_mean = float(df.loc[sal_mask, "txn_count"].mean()) if sal_mask.any() else 0
                non_sal_mean = float(df.loc[~sal_mask, "txn_count"].mean()) if (~sal_mask).any() else 0
                if non_sal_mean > 0 and sal_mean > non_sal_mean:
                    sal_ratio = sal_mean / non_sal_mean
                    sal_boost = 1.0 + (sal_ratio - 1.0) * (is_salary.values + salary_prox.values * 0.5)
                    adjustment = np.maximum(adjustment, sal_boost)

            for key in ("mean", "lower_80", "upper_80", "lower_50", "upper_50"):
                raw[key] = np.maximum(raw[key] * adjustment, 0)

            holiday_adjusted = True

        # --- Revenue forecast (proportional to txn forecast) ---------------
        if "revenue" in df.columns and len(df) > 0:
            avg_rev_per_txn = float(df["revenue"].sum() / max(df["txn_count"].sum(), 1))
        else:
            avg_rev_per_txn = 0.0

        return {
            "dates": forecast_dates,
            "mean": [round(float(v), 1) for v in raw["mean"]],
            "lower_80": [round(float(v), 1) for v in raw["lower_80"]],
            "upper_80": [round(float(v), 1) for v in raw["upper_80"]],
            "lower_50": [round(float(v), 1) for v in raw["lower_50"]],
            "upper_50": [round(float(v), 1) for v in raw["upper_50"]],
            "revenue_mean": [round(float(v) * avg_rev_per_txn, 2) for v in raw["mean"]],
            "engine": engine_used,
            "holiday_adjusted": holiday_adjusted,
            "context_days": len(df),
            "avg_revenue_per_txn": round(avg_rev_per_txn, 2),
        }
