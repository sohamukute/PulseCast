"""
PulseCast — API Client.

HTTP client for communicating with the FastAPI backend.
All frontend pages use this instead of importing backend directly.
"""

from __future__ import annotations

import io
import requests
import streamlit as st
from typing import Any

API_BASE = "http://127.0.0.1:8000/api"
TIMEOUT = 30


def _url(path: str) -> str:
    return f"{API_BASE}/{path.lstrip('/')}"


def _handle_response(r: requests.Response) -> dict:
    """Raise friendly errors for non-200 responses."""
    if r.status_code == 200:
        return r.json()
    try:
        detail = r.json().get("detail", r.text)
    except Exception:
        detail = r.text
    raise RuntimeError(f"API error ({r.status_code}): {detail}")


# ── Health ───────────────────────────────────────────────────────────

@st.cache_data(ttl=10)
def get_health() -> dict:
    """GET /api/health"""
    try:
        r = requests.get(_url("health"), timeout=5)
        return r.json()
    except Exception:
        return {"status": "unreachable"}


def clear_cache() -> dict:
    """POST /api/cache/clear"""
    r = requests.post(_url("cache/clear"), timeout=TIMEOUT)
    return _handle_response(r)


# ── Demo ─────────────────────────────────────────────────────────────

@st.cache_data(ttl=300, show_spinner=False)
def get_demo(merchant_type: str = "kirana", days: int = 365) -> dict:
    """GET /api/demo"""
    r = requests.get(
        _url("demo"),
        params={"merchant_type": merchant_type, "days": days},
        timeout=TIMEOUT,
    )
    return _handle_response(r)


# ── Upload CSV ───────────────────────────────────────────────────────

def upload_csv(file_bytes: bytes, filename: str) -> dict:
    """POST /api/upload-csv"""
    r = requests.post(
        _url("upload-csv"),
        files={"file": (filename, io.BytesIO(file_bytes), "text/csv")},
        timeout=TIMEOUT,
    )
    return _handle_response(r)


# ── Forecast ─────────────────────────────────────────────────────────

@st.cache_data(ttl=300, show_spinner=False)
def get_forecast(
    daily_data: list[dict],
    horizon: int = 30,
    festival_dates: dict | None = None,
    salary_days: list[int] | None = None,
) -> dict:
    """POST /api/forecast"""
    body: dict[str, Any] = {
        "daily_data": daily_data,
        "horizon": horizon,
    }
    if festival_dates:
        body["festival_dates"] = festival_dates
    if salary_days:
        body["salary_days"] = salary_days
    r = requests.post(_url("forecast"), json=body, timeout=TIMEOUT)
    return _handle_response(r)


# ── Insights ─────────────────────────────────────────────────────────

@st.cache_data(ttl=300, show_spinner=False)
def get_insights(
    daily_data: list[dict],
    forecast_data: dict | None = None,
    festival_dates: dict | None = None,
    salary_days: list[int] | None = None,
) -> dict:
    """POST /api/insights"""
    body: dict[str, Any] = {"daily_data": daily_data}
    if forecast_data:
        body["forecast_data"] = forecast_data
    if festival_dates:
        body["festival_dates"] = festival_dates
    if salary_days:
        body["salary_days"] = salary_days
    r = requests.post(_url("insights"), json=body, timeout=TIMEOUT)
    return _handle_response(r)


def get_alerts(
    daily_data: list[dict],
    forecast: dict | None = None,
) -> dict:
    """POST /api/insights/alerts"""
    body: dict[str, Any] = {"daily_data": daily_data}
    if forecast:
        body["forecast"] = forecast
    r = requests.post(_url("insights/alerts"), json=body, timeout=TIMEOUT)
    return _handle_response(r)


# ── Pipeline ─────────────────────────────────────────────────────────

@st.cache_data(ttl=300, show_spinner=False)
def run_pipeline(
    daily_data: list[dict],
    horizon: int = 30,
    include_festivals: bool = True,
    include_salary_detection: bool = True,
    merchant_type: str | None = None,
    use_cache: bool = True,
) -> dict:
    """POST /api/pipeline"""
    body: dict[str, Any] = {
        "daily_data": daily_data,
        "horizon": horizon,
        "include_festivals": include_festivals,
        "include_salary_detection": include_salary_detection,
        "use_cache": use_cache,
    }
    if merchant_type:
        body["merchant_type"] = merchant_type
    r = requests.post(_url("pipeline"), json=body, timeout=60)
    return _handle_response(r)


# ── Compare ──────────────────────────────────────────────────────────

@st.cache_data(ttl=300, show_spinner=False)
def compare_merchants(
    merchant_types: list[str],
    days: int = 365,
    horizon: int = 30,
) -> dict:
    """POST /api/compare"""
    r = requests.post(
        _url("compare"),
        json={
            "merchant_types": merchant_types,
            "days": days,
            "horizon": horizon,
        },
        timeout=60,
    )
    return _handle_response(r)


# ── Festivals ────────────────────────────────────────────────────────

@st.cache_data(ttl=3600)
def get_festivals(year: int) -> dict:
    """GET /api/festivals/{year}"""
    r = requests.get(_url(f"festivals/{year}"), timeout=TIMEOUT)
    return _handle_response(r)


# ── Export ────────────────────────────────────────────────────────────

def export_report(
    daily_data: list[dict],
    forecast: dict,
    fmt: str = "json",
    insights: dict | None = None,
    summary: dict | None = None,
    merchant_type: str | None = None,
) -> requests.Response:
    """POST /api/export?format=json|csv — returns raw Response for download."""
    body: dict[str, Any] = {
        "daily_data": daily_data,
        "forecast": forecast,
    }
    if insights:
        body["insights"] = insights
    if summary:
        body["summary"] = summary
    if merchant_type:
        body["merchant_type"] = merchant_type
    r = requests.post(
        _url(f"export?format={fmt}"),
        json=body,
        timeout=TIMEOUT,
    )
    r.raise_for_status()
    return r
