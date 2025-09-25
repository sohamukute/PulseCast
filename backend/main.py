"""
PulseCast — FastAPI entry point (CP5: production-grade).

Middleware stack:
  - CORS (permissive for Streamlit)
  - Request timing (X-Process-Time header)
  - Rate limiter (120 rpm per IP)
  - Global exception handlers (validation, value, generic)

Routers:
  /api/upload-csv     — CSV upload & auto-detect
  /api/demo           — NPCI-calibrated synthetic data
  /api/forecast       — TimesFM / Statistical forecast
  /api/insights       — BI metrics, surges, alerts, savings
  /api/festivals      — Live festival API proxy
  /api/pipeline       — Full orchestration (single-call)
  /api/export         — Downloadable JSON/CSV report
  /api/compare        — Multi-merchant comparison
  /api/health         — Enhanced system health + cache stats
"""

from __future__ import annotations

import logging
import platform
import sys
import time
from contextlib import asynccontextmanager
from datetime import date

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.config import get_settings
from backend.middleware import (
    TimingMiddleware,
    RateLimiterMiddleware,
    configure_logging,
    register_exception_handlers,
)
from backend.routers import upload, forecast, insights, demo, festivals
from backend.routers import pipeline, export, compare

logger = logging.getLogger("pulsecast")

# ── App start timestamp ──────────────────────────────────────────────
_app_start_time: float = 0.0

# ── Lifespan ─────────────────────────────────────────────────────────


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Pre-load caches, configure logging, warm up services on startup."""
    global _app_start_time
    _app_start_time = time.time()

    settings = get_settings()
    configure_logging(debug=settings.debug)

    logger.info(
        "PulseCast starting — horizon=%d, country=%s, debug=%s",
        settings.forecast_horizon, settings.country_code, settings.debug,
    )

    # Pre-warm festival cache for current year
    from backend.services.festival_api import get_festival_service

    svc = get_festival_service()
    try:
        await svc.get_festivals(date.today().year)
        logger.info("Festival cache warmed for %d", date.today().year)
    except Exception as exc:
        logger.warning("Festival cache warm-up failed: %s", exc)

    # Pre-initialise forecast cache singleton
    from backend.services.cache import get_forecast_cache
    get_forecast_cache()
    logger.info("Forecast cache initialised")

    yield
    logger.info("PulseCast shutting down")


# ── OpenAPI metadata ─────────────────────────────────────────────────

_TAGS_METADATA = [
    {"name": "Pipeline", "description": "Full orchestration — single call, complete result"},
    {"name": "Upload", "description": "CSV upload with auto-format detection"},
    {"name": "Demo", "description": "NPCI-calibrated synthetic data generation"},
    {"name": "Forecast", "description": "TimesFM / Statistical forecast engine"},
    {"name": "Insights", "description": "BI metrics: surges, alerts, savings, festival impact"},
    {"name": "Festivals", "description": "Live festival data from Calendarific / Nager.Date"},
    {"name": "Compare", "description": "Multi-merchant side-by-side comparison"},
    {"name": "Export", "description": "Download forecast + insights as JSON/CSV"},
    {"name": "Health", "description": "System health, cache stats, version info"},
]

app = FastAPI(
    title="PulseCast",
    description=(
        "# UPI Merchant Transaction Volume Forecaster\n\n"
        "Powered by **TimesFM** (ICML 2024) · Festival-aware patterns · Dynamic holiday intervention\n\n"
        "## Architecture\n"
        "- **Dual Engine**: TimesFM 2.0 zero-shot (GPU/CPU) + statistical fallback\n"
        "- **Holiday Layer**: Calendarific → Nager.Date → LRU cache (post-hoc adjustment)\n"
        "- **BI Suite**: Surge detection, actionable alerts, savings simulator, festival impact\n"
        "- **Data**: NPCI-calibrated synthetic generator or CSV upload (PhonePe/Paytm/GPay)\n\n"
        "## Quick Start\n"
        "1. `POST /api/demo` → get synthetic data\n"
        "2. `POST /api/pipeline` → run full analysis\n"
        "3. `POST /api/export?format=csv` → download report\n"
    ),
    version="2.0.0",
    lifespan=lifespan,
    openapi_tags=_TAGS_METADATA,
    docs_url="/docs",
    redoc_url="/redoc",
    contact={"name": "PulseCast", "url": "https://github.com/pulsecast"},
    license_info={"name": "MIT", "url": "https://opensource.org/licenses/MIT"},
)

# ── Middleware Stack (order matters: outermost first) ────────────────

# 1. CORS — must be outermost for preflight handling
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Process-Time", "X-Request-ID", "X-RateLimit-Limit", "X-RateLimit-Remaining"],
)

# 2. Rate limiter
app.add_middleware(RateLimiterMiddleware, rpm=120)

# 3. Request timing + request-ID injection
app.add_middleware(TimingMiddleware)

# 4. Global exception handlers
register_exception_handlers(app)

# ── Routers ──────────────────────────────────────────────────────────

app.include_router(pipeline.router, prefix="/api", tags=["Pipeline"])
app.include_router(upload.router,   prefix="/api", tags=["Upload"])
app.include_router(forecast.router, prefix="/api", tags=["Forecast"])
app.include_router(insights.router, prefix="/api", tags=["Insights"])
app.include_router(demo.router,     prefix="/api", tags=["Demo"])
app.include_router(festivals.router, prefix="/api", tags=["Festivals"])
app.include_router(compare.router,  prefix="/api", tags=["Compare"])
app.include_router(export.router,   prefix="/api", tags=["Export"])


# ── Enhanced Health Endpoint ─────────────────────────────────────────


@app.get("/api/health", tags=["Health"])
async def health():
    """
    Comprehensive system health check.

    Returns:
      - Server status & uptime
      - Configuration summary
      - Forecast engine status
      - Cache statistics
      - Python environment info
    """
    from backend.services.cache import get_forecast_cache
    from backend.services.forecaster import _check_timesfm

    settings = get_settings()
    cache = get_forecast_cache()

    uptime_seconds = round(time.time() - _app_start_time, 1) if _app_start_time else 0

    return {
        "status": "healthy",
        "version": "2.0.0",
        "uptime_seconds": uptime_seconds,
        "config": {
            "forecast_horizon": settings.forecast_horizon,
            "country": settings.country_code,
            "calendarific_configured": bool(settings.calendarific_api_key),
            "history_min_days": settings.history_min_days,
            "history_max_days": settings.history_max_days,
            "surge_z_threshold": settings.surge_z_threshold,
            "debug": settings.debug,
        },
        "engines": {
            "timesfm_available": _check_timesfm(),
            "statistical_available": True,
            "model_name": settings.timesfm_model_name,
        },
        "cache": cache.stats(),
        "environment": {
            "python": sys.version.split()[0],
            "platform": platform.system(),
            "arch": platform.machine(),
        },
    }


@app.post("/api/cache/clear", tags=["Health"])
async def clear_cache():
    """Clear the forecast cache. Returns number of evicted entries."""
    from backend.services.cache import get_forecast_cache
    cache = get_forecast_cache()
    count = cache.invalidate()
    return {"cleared": count, "status": "ok"}
