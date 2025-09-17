"""
Business Intelligence Engine — metrics, surge detection, alerts, savings simulator.

CP4 Implementation:
  - Dynamic before/after metrics (holiday impact measurement)
  - Z-score surge detection with configurable threshold
  - Template-based actionable alert engine
  - Financial savings simulator (emergency loan, stockout avoidance, inventory prep)
"""

from __future__ import annotations

import logging
import math
from datetime import datetime, timedelta

import numpy as np
import pandas as pd

from backend.config import get_settings

logger = logging.getLogger("pulsecast.intelligence")


# ---------------------------------------------------------------------------
# Basic descriptive stats (existing CP2)
# ---------------------------------------------------------------------------

def compute_basic_stats(daily_data: pd.DataFrame) -> dict:
    """Compute basic descriptive stats from daily data."""
    if daily_data.empty:
        return {}

    df = daily_data.copy()
    df["date"] = pd.to_datetime(df["date"])

    return {
        "total_days": len(df),
        "total_transactions": int(df["txn_count"].sum()),
        "total_revenue": round(float(df["revenue"].sum()), 2),
        "avg_daily_txns": round(float(df["txn_count"].mean()), 1),
        "avg_daily_revenue": round(float(df["revenue"].mean()), 2),
        "max_daily_txns": int(df["txn_count"].max()),
        "min_daily_txns": int(df["txn_count"].min()),
        "std_daily_txns": round(float(df["txn_count"].std()), 1),
        "weekday_avg": round(float(df[df["date"].dt.dayofweek < 5]["txn_count"].mean()), 1),
        "weekend_avg": round(float(df[df["date"].dt.dayofweek >= 5]["txn_count"].mean()), 1),
    }


# ---------------------------------------------------------------------------
# Surge Detection — Z-score based
# ---------------------------------------------------------------------------

def detect_surges(
    daily_data: pd.DataFrame,
    z_threshold: float | None = None,
    rolling_window: int = 21,
) -> list[dict]:
    """
    Detect transaction surges using rolling z-score.

    A surge occurs when the z-score (relative to a rolling window)
    exceeds the configured threshold.

    Returns list of surge event dicts:
        [{date, txn_count, z_score, rolling_mean, severity}, ...]
    """
    settings = get_settings()
    z_threshold = z_threshold or settings.surge_z_threshold

    df = daily_data.copy()
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values("date").reset_index(drop=True)

    if len(df) < rolling_window + 1:
        return []

    df["rolling_mean"] = df["txn_count"].rolling(window=rolling_window, min_periods=7).mean()
    df["rolling_std"] = df["txn_count"].rolling(window=rolling_window, min_periods=7).std()

    surges = []
    for _, row in df.iterrows():
        if pd.isna(row["rolling_mean"]) or pd.isna(row["rolling_std"]):
            continue
        if row["rolling_std"] < 1:
            continue

        z_score = (row["txn_count"] - row["rolling_mean"]) / row["rolling_std"]

        if z_score >= z_threshold:
            severity = "moderate" if z_score < 3.0 else "high" if z_score < 4.0 else "extreme"
            surges.append({
                "date": row["date"].strftime("%Y-%m-%d"),
                "txn_count": int(row["txn_count"]),
                "z_score": round(float(z_score), 2),
                "rolling_mean": round(float(row["rolling_mean"]), 1),
                "severity": severity,
            })

    return surges


# ---------------------------------------------------------------------------
# Before/After Festival Impact Analysis
# ---------------------------------------------------------------------------

def compute_festival_impact(
    daily_data: pd.DataFrame,
    festival_dates: dict[str, dict],
    pre_window: int | None = None,
    post_window: int | None = None,
) -> list[dict]:
    """
    Compute before/after impact metrics for each festival.

    Compares:
      - Baseline: avg txn_count in the 14 days before the pre-holiday window
      - Pre-holiday: avg txn_count in [fest - pre_window, fest)
      - Festival day: actual txn_count on the day
      - Post-holiday: avg txn_count in (fest, fest + post_window]

    Returns list of festival impact dicts.
    """
    settings = get_settings()
    pre_window = pre_window or settings.pre_holiday_window
    post_window = post_window or settings.post_holiday_window

    df = daily_data.copy()
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values("date").set_index("date")

    results = []

    for d_str, info in festival_dates.items():
        try:
            fest_date = pd.Timestamp(d_str)
        except Exception:
            continue

        # Check if festival is in data range
        if fest_date < df.index.min() or fest_date > df.index.max():
            continue

        # Baseline: 14 days preceding the pre-window
        baseline_start = fest_date - timedelta(days=pre_window + 14)
        baseline_end = fest_date - timedelta(days=pre_window + 1)
        baseline = df.loc[baseline_start:baseline_end, "txn_count"]

        # Pre-holiday window
        pre_start = fest_date - timedelta(days=pre_window)
        pre_end = fest_date - timedelta(days=1)
        pre_data = df.loc[pre_start:pre_end, "txn_count"]

        # Festival day
        fest_data = df.loc[fest_date:fest_date, "txn_count"]

        # Post-holiday window
        post_start = fest_date + timedelta(days=1)
        post_end = fest_date + timedelta(days=post_window)
        post_data = df.loc[post_start:post_end, "txn_count"]

        baseline_avg = float(baseline.mean()) if len(baseline) > 0 else None
        pre_avg = float(pre_data.mean()) if len(pre_data) > 0 else None
        fest_txn = int(fest_data.iloc[0]) if len(fest_data) > 0 else None
        post_avg = float(post_data.mean()) if len(post_data) > 0 else None

        # Compute multipliers
        if baseline_avg and baseline_avg > 0:
            pre_mult = round(pre_avg / baseline_avg, 2) if pre_avg else None
            fest_mult = round(fest_txn / baseline_avg, 2) if fest_txn else None
            post_mult = round(post_avg / baseline_avg, 2) if post_avg else None
        else:
            pre_mult = fest_mult = post_mult = None

        results.append({
            "date": d_str,
            "name": info.get("name", "Unknown"),
            "impact_category": info.get("impact_category", "low"),
            "baseline_avg": round(baseline_avg, 1) if baseline_avg else None,
            "pre_holiday_avg": round(pre_avg, 1) if pre_avg else None,
            "festival_day_txns": fest_txn,
            "post_holiday_avg": round(post_avg, 1) if post_avg else None,
            "pre_multiplier": pre_mult,
            "festival_multiplier": fest_mult,
            "post_multiplier": post_mult,
        })

    return results


# ---------------------------------------------------------------------------
# Alert Engine — template-based actionable alerts
# ---------------------------------------------------------------------------

_ALERT_TEMPLATES = {
    "upcoming_festival": {
        "icon": "🎉",
        "priority": "high",
        "template": "**{name}** in {days} days! Historically {mult:.1f}× normal volume. "
                     "Prepare inventory and cash reserves.",
    },
    "predicted_surge": {
        "icon": "📈",
        "priority": "high",
        "template": "Predicted transaction surge on {date}: ~{predicted:.0f} txns "
                     "({pct_above:.0f}% above average). Ensure POS system capacity.",
    },
    "predicted_dip": {
        "icon": "📉",
        "priority": "medium",
        "template": "Expected low volume on {date}: ~{predicted:.0f} txns. "
                     "Consider reduced staffing or promotions.",
    },
    "salary_day_prep": {
        "icon": "💰",
        "priority": "medium",
        "template": "Salary day ({day}th) in {days} days. Expected {mult:.1f}× normal volume. "
                     "Stock high-demand items.",
    },
    "savings_opportunity": {
        "icon": "💡",
        "priority": "low",
        "template": "Forecasting can save ~₹{savings:,.0f}/month by avoiding {reason}.",
    },
    "trend_alert": {
        "icon": "📊",
        "priority": "medium",
        "template": "{direction} trend detected: {pct_change:+.1f}% over last {period} days.",
    },
}


def generate_alerts(
    daily_data: pd.DataFrame,
    forecast_data: dict | None = None,
    festival_dates: dict[str, dict] | None = None,
    salary_days: list[int] | None = None,
) -> list[dict]:
    """
    Generate actionable business alerts based on history, forecast, and events.

    Returns list of alert dicts:
        [{icon, priority, type, message, date}, ...]
    """
    settings = get_settings()
    alerts: list[dict] = []

    df = daily_data.copy()
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values("date")
    avg_txn = float(df["txn_count"].mean())
    today = pd.Timestamp.now().normalize()

    # --- 1. Upcoming festival alerts ------------------------------------
    if festival_dates:
        for d_str, info in festival_dates.items():
            try:
                fest_date = pd.Timestamp(d_str)
            except Exception:
                continue
            days_until = (fest_date - today).days
            if 0 < days_until <= settings.pre_holiday_window + 7:
                mult = info.get("impact_multiplier", 1.5)
                if mult >= 1.3:
                    alerts.append({
                        "icon": "🎉",
                        "priority": "high",
                        "type": "upcoming_festival",
                        "message": _ALERT_TEMPLATES["upcoming_festival"]["template"].format(
                            name=info.get("name", "Festival"),
                            days=days_until,
                            mult=mult,
                        ),
                        "date": d_str,
                    })

    # --- 2. Forecast-based alerts ----------------------------------------
    if forecast_data and "dates" in forecast_data and "mean" in forecast_data:
        for i, (fc_date, fc_mean) in enumerate(zip(forecast_data["dates"], forecast_data["mean"])):
            if avg_txn > 0:
                pct_above = ((fc_mean - avg_txn) / avg_txn) * 100
                if pct_above > 50:
                    alerts.append({
                        "icon": "📈",
                        "priority": "high",
                        "type": "predicted_surge",
                        "message": _ALERT_TEMPLATES["predicted_surge"]["template"].format(
                            date=fc_date, predicted=fc_mean, pct_above=pct_above,
                        ),
                        "date": fc_date,
                    })
                elif pct_above < -30:
                    alerts.append({
                        "icon": "📉",
                        "priority": "medium",
                        "type": "predicted_dip",
                        "message": _ALERT_TEMPLATES["predicted_dip"]["template"].format(
                            date=fc_date, predicted=fc_mean,
                        ),
                        "date": fc_date,
                    })

    # --- 3. Salary day prep -----------------------------------------------
    if salary_days:
        for sd in salary_days:
            # Find next occurrence of this day-of-month
            this_month_target = today.replace(day=min(sd, 28))
            if this_month_target <= today:
                # Next month
                if today.month == 12:
                    this_month_target = this_month_target.replace(year=today.year + 1, month=1)
                else:
                    this_month_target = this_month_target.replace(month=today.month + 1)

            days_until = (this_month_target - today).days
            if 0 < days_until <= 5:
                # Compute historical salary day multiplier
                sal_mask = df["date"].dt.day == sd
                sal_avg = float(df.loc[sal_mask, "txn_count"].mean()) if sal_mask.any() else avg_txn
                mult = sal_avg / avg_txn if avg_txn > 0 else 1.0
                if mult > 1.2:
                    alerts.append({
                        "icon": "💰",
                        "priority": "medium",
                        "type": "salary_day_prep",
                        "message": _ALERT_TEMPLATES["salary_day_prep"]["template"].format(
                            day=sd, days=days_until, mult=mult,
                        ),
                        "date": this_month_target.strftime("%Y-%m-%d"),
                    })

    # --- 4. Trend alert ---------------------------------------------------
    if len(df) >= 14:
        recent_7 = float(df["txn_count"].tail(7).mean())
        prior_7 = float(df["txn_count"].iloc[-14:-7].mean())
        if prior_7 > 0:
            pct_change = ((recent_7 - prior_7) / prior_7) * 100
            if abs(pct_change) >= 15:
                direction = "Upward" if pct_change > 0 else "Downward"
                alerts.append({
                    "icon": "📊",
                    "priority": "medium",
                    "type": "trend_alert",
                    "message": _ALERT_TEMPLATES["trend_alert"]["template"].format(
                        direction=direction, pct_change=pct_change, period=7,
                    ),
                    "date": today.strftime("%Y-%m-%d"),
                })

    # Sort by priority
    priority_order = {"high": 0, "medium": 1, "low": 2}
    alerts.sort(key=lambda a: priority_order.get(a.get("priority", "low"), 3))

    return alerts


# ---------------------------------------------------------------------------
# Savings Simulator — quantifies forecasting value
# ---------------------------------------------------------------------------

def compute_savings(
    daily_data: pd.DataFrame,
    forecast_data: dict | None = None,
    festival_dates: dict[str, dict] | None = None,
) -> dict:
    """
    Compute estimated monthly savings from having accurate forecasts.

    Three savings categories:
      1. Emergency loan avoidance: By predicting cash needs, merchants avoid
         high-interest merchant cash advances (36% APR typical)
      2. Stockout prevention: Predicting surges prevents lost sales
      3. Inventory optimisation: Predicting dips reduces overstock waste

    Returns savings breakdown dict.
    """
    settings = get_settings()
    df = daily_data.copy()
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values("date")

    avg_daily_rev = float(df["revenue"].mean()) if "revenue" in df.columns else 0
    avg_daily_txn = float(df["txn_count"].mean())
    std_daily_txn = float(df["txn_count"].std()) if len(df) > 1 else 0
    total_days = len(df)
    monthly_rev = avg_daily_rev * 30

    # --- 1. Emergency Loan Avoidance -----------------------------------
    # Without forecasting: ~2 emergency loans/quarter for cash shortfalls
    # Each loan = 10% of monthly revenue for 30 days at 36% APR
    loan_amount = monthly_rev * 0.10
    monthly_interest = loan_amount * (settings.emergency_loan_interest_rate / 12)
    emergency_loan_savings = round(monthly_interest * 2 / 3, 2)  # 2 loans per quarter → monthly

    # --- 2. Stockout Prevention ----------------------------------------
    # Estimate: without forecasting, ~3 stockout events per month during surges
    # With forecasting, reduce by 80%
    surges = detect_surges(df) if len(df) >= 22 else []
    monthly_surges = len(surges) / max(total_days / 30, 1) if total_days > 0 else 0
    preventable = monthly_surges * 0.8
    stockout_savings = round(preventable * settings.avg_stockout_loss_per_event, 2)

    # --- 3. Inventory Optimisation -------------------------------------
    # Overstock waste: ~5% of daily revenue on low-traffic days
    # Forecasting reduces overstock by 60%
    low_days = df[df["txn_count"] < (avg_daily_txn - std_daily_txn)]
    overstock_rate = len(low_days) / max(total_days, 1)
    monthly_overstock_waste = avg_daily_rev * overstock_rate * 30 * 0.05
    inventory_savings = round(monthly_overstock_waste * 0.6, 2)

    # --- 4. Festival preparation bonus ----------------------------------
    festival_bonus = 0.0
    if festival_dates:
        high_impact = [f for f in festival_dates.values()
                       if f.get("impact_category") == "high"]
        # Each correctly anticipated high-impact festival: ~₹5000 extra revenue
        annual_high = len(high_impact)
        festival_bonus = round(annual_high * 5000 / 12, 2)

    total_monthly = round(
        emergency_loan_savings + stockout_savings + inventory_savings + festival_bonus, 2
    )

    return {
        "total_monthly_savings": total_monthly,
        "total_annual_savings": round(total_monthly * 12, 2),
        "breakdown": {
            "emergency_loan_avoidance": {
                "monthly": emergency_loan_savings,
                "description": f"Avoid {settings.emergency_loan_interest_rate*100:.0f}% APR merchant cash advances",
                "methodology": "Predicted cash needs reduce emergency borrowing by ~2 loans/quarter",
            },
            "stockout_prevention": {
                "monthly": stockout_savings,
                "description": f"Prevent ₹{settings.avg_stockout_loss_per_event:,.0f} loss per stockout event",
                "methodology": f"Detected ~{monthly_surges:.1f} surge events/month, 80% preventable with forecasting",
            },
            "inventory_optimisation": {
                "monthly": inventory_savings,
                "description": "Reduce overstock waste on predicted low-traffic days",
                "methodology": f"{overstock_rate*100:.1f}% of days are low-traffic, saving 60% of overstock waste",
            },
            "festival_preparation": {
                "monthly": festival_bonus,
                "description": "Extra revenue from correctly anticipating festival demand",
                "methodology": f"{len(high_impact) if festival_dates else 0} high-impact festivals/year",
            },
        },
        "monthly_revenue": round(monthly_rev, 2),
        "savings_as_pct_revenue": round(total_monthly / max(monthly_rev, 1) * 100, 2),
    }


# ---------------------------------------------------------------------------
# Forecast Summary — aggregate forecast metrics
# ---------------------------------------------------------------------------

def compute_forecast_summary(
    daily_data: pd.DataFrame,
    forecast_data: dict,
) -> dict:
    """
    Compute summary metrics from forecast results.

    Returns:
        - predicted_30d_txns, predicted_30d_revenue
        - peak_day (date + predicted txns)
        - low_day (date + predicted txns)
        - trend direction + magnitude
        - forecast vs historical comparison
    """
    fc_mean = forecast_data.get("mean", [])
    fc_dates = forecast_data.get("dates", [])
    fc_revenue = forecast_data.get("revenue_mean", [])

    if not fc_mean:
        return {}

    df = daily_data.copy()
    df["date"] = pd.to_datetime(df["date"])
    hist_avg = float(df["txn_count"].mean())
    hist_std = float(df["txn_count"].std()) if len(df) > 1 else 0

    fc_arr = np.array(fc_mean)
    peak_idx = int(np.argmax(fc_arr))
    low_idx = int(np.argmin(fc_arr))

    predicted_total_txns = round(float(fc_arr.sum()), 0)
    predicted_avg = float(fc_arr.mean())
    predicted_total_rev = round(sum(fc_revenue), 2) if fc_revenue else 0

    # Trend: compare first week average vs last week average of forecast
    first_week = float(fc_arr[:7].mean())
    last_week = float(fc_arr[-7:].mean()) if len(fc_arr) >= 14 else first_week
    trend_pct = ((last_week - first_week) / first_week * 100) if first_week > 0 else 0

    return {
        "predicted_30d_txns": int(predicted_total_txns),
        "predicted_30d_revenue": predicted_total_rev,
        "predicted_avg_daily_txns": round(predicted_avg, 1),
        "peak_day": {
            "date": fc_dates[peak_idx] if fc_dates else None,
            "predicted_txns": round(fc_mean[peak_idx], 1) if fc_mean else None,
        },
        "low_day": {
            "date": fc_dates[low_idx] if fc_dates else None,
            "predicted_txns": round(fc_mean[low_idx], 1) if fc_mean else None,
        },
        "forecast_vs_historical": {
            "historical_avg": round(hist_avg, 1),
            "forecast_avg": round(predicted_avg, 1),
            "change_pct": round((predicted_avg - hist_avg) / max(hist_avg, 1) * 100, 1),
        },
        "trend": {
            "direction": "up" if trend_pct > 5 else "down" if trend_pct < -5 else "stable",
            "magnitude_pct": round(trend_pct, 1),
        },
        "engine": forecast_data.get("engine", "unknown"),
    }


# ---------------------------------------------------------------------------
# Full insights bundle
# ---------------------------------------------------------------------------

def compute_full_insights(
    daily_data: pd.DataFrame,
    forecast_data: dict | None = None,
    festival_dates: dict[str, dict] | None = None,
    salary_days: list[int] | None = None,
) -> dict:
    """
    Compute the complete BI insights package.

    Returns a dict with:
        basic_stats, surges, festival_impact, alerts, savings, forecast_summary
    """
    result: dict = {
        "basic_stats": compute_basic_stats(daily_data),
        "surges": detect_surges(daily_data),
    }

    if festival_dates:
        result["festival_impact"] = compute_festival_impact(daily_data, festival_dates)
    else:
        result["festival_impact"] = []

    result["alerts"] = generate_alerts(
        daily_data,
        forecast_data=forecast_data,
        festival_dates=festival_dates,
        salary_days=salary_days,
    )

    result["savings"] = compute_savings(
        daily_data,
        forecast_data=forecast_data,
        festival_dates=festival_dates,
    )

    if forecast_data:
        result["forecast_summary"] = compute_forecast_summary(daily_data, forecast_data)
    else:
        result["forecast_summary"] = {}

    return result
