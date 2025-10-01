"""
Tests for CP5 — API Endpoints (pipeline, export, compare, health).
"""

from __future__ import annotations

import json
import pytest
from datetime import date, timedelta
from unittest.mock import AsyncMock, patch, MagicMock

import pandas as pd
from fastapi.testclient import TestClient

from backend.main import app


@pytest.fixture
def client():
    """FastAPI test client."""
    return TestClient(app)


@pytest.fixture
def sample_daily_data():
    """Generate 120 days of sample data for testing."""
    records = []
    base = date.today() - timedelta(days=120)
    for i in range(120):
        d = base + timedelta(days=i)
        dow = d.weekday()
        txn = 80 + (10 if dow < 5 else -10) + (i % 7) * 3
        rev = txn * 150.0
        records.append({
            "date": d.isoformat(),
            "txn_count": txn,
            "revenue": round(rev, 2),
        })
    return records


# ── Health Endpoint ──────────────────────────────────────────────────

class TestHealthEndpoint:
    """Tests for enhanced /api/health."""

    def test_health_returns_200(self, client):
        resp = client.get("/api/health")
        assert resp.status_code == 200

    def test_health_has_required_fields(self, client):
        resp = client.get("/api/health")
        data = resp.json()
        assert data["status"] == "healthy"
        assert "version" in data
        assert "config" in data
        assert "engines" in data
        assert "cache" in data
        assert "environment" in data

    def test_health_config_fields(self, client):
        resp = client.get("/api/health")
        config = resp.json()["config"]
        assert "forecast_horizon" in config
        assert "country" in config
        assert "calendarific_configured" in config

    def test_health_engine_status(self, client):
        resp = client.get("/api/health")
        engines = resp.json()["engines"]
        assert "statistical_available" in engines
        assert engines["statistical_available"] is True

    def test_health_cache_stats(self, client):
        resp = client.get("/api/health")
        cache = resp.json()["cache"]
        assert "size" in cache
        assert "hits" in cache
        assert "misses" in cache


# ── Cache Clear Endpoint ─────────────────────────────────────────────

class TestCacheClear:

    def test_clear_cache(self, client):
        resp = client.post("/api/cache/clear")
        assert resp.status_code == 200
        data = resp.json()
        assert "cleared" in data
        assert data["status"] == "ok"


# ── Demo Endpoint ────────────────────────────────────────────────────

class TestDemoEndpoint:

    def test_demo_default_params(self, client):
        resp = client.get("/api/demo")
        assert resp.status_code == 200
        data = resp.json()
        assert "summary" in data
        assert "daily_data" in data
        assert data["summary"]["is_synthetic"] is True

    def test_demo_custom_merchant_type(self, client):
        resp = client.get("/api/demo?merchant_type=restaurant&days=90")
        assert resp.status_code == 200
        data = resp.json()
        assert data["summary"]["merchant_type"] == "restaurant"
        assert data["summary"]["total_days"] == 90


# ── Forecast Endpoint ────────────────────────────────────────────────

class TestForecastEndpoint:

    def test_forecast_with_valid_data(self, client, sample_daily_data):
        resp = client.post("/api/forecast", json={
            "daily_data": sample_daily_data,
            "horizon": 14,
        })
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["dates"]) == 14
        assert len(data["mean"]) == 14
        assert data["engine"] in ("timesfm", "statistical")

    def test_forecast_empty_data_error(self, client):
        resp = client.post("/api/forecast", json={"daily_data": []})
        assert resp.status_code == 400

    def test_forecast_too_few_days(self, client):
        records = [
            {"date": "2024-01-01", "txn_count": 100, "revenue": 5000},
            {"date": "2024-01-02", "txn_count": 110, "revenue": 5500},
        ]
        resp = client.post("/api/forecast", json={"daily_data": records})
        assert resp.status_code == 400


# ── Insights Endpoint ────────────────────────────────────────────────

class TestInsightsEndpoint:

    def test_insights_full(self, client, sample_daily_data):
        resp = client.post("/api/insights", json={
            "daily_data": sample_daily_data,
        })
        assert resp.status_code == 200
        data = resp.json()
        assert "basic_stats" in data
        assert "surges" in data
        assert "alerts" in data
        assert "savings" in data

    def test_insights_surges(self, client, sample_daily_data):
        resp = client.post("/api/insights/surges", json={
            "daily_data": sample_daily_data,
        })
        assert resp.status_code == 200
        assert "surges" in resp.json()

    def test_insights_alerts(self, client, sample_daily_data):
        resp = client.post("/api/insights/alerts", json={
            "daily_data": sample_daily_data,
        })
        assert resp.status_code == 200
        data = resp.json()
        assert "alerts" in data
        assert "count" in data

    def test_insights_savings(self, client, sample_daily_data):
        resp = client.post("/api/insights/savings", json={
            "daily_data": sample_daily_data,
        })
        assert resp.status_code == 200
        data = resp.json()
        assert "total_monthly_savings" in data


# ── Pipeline Endpoint ────────────────────────────────────────────────

class TestPipelineEndpoint:

    def test_pipeline_full_run(self, client, sample_daily_data):
        resp = client.post("/api/pipeline", json={
            "daily_data": sample_daily_data,
            "horizon": 14,
            "include_festivals": False,  # Skip external API during tests
            "include_salary_detection": True,
        })
        assert resp.status_code == 200
        data = resp.json()
        assert "summary" in data
        assert "salary_days" in data
        assert "forecast" in data
        assert "insights" in data
        assert "meta" in data

    def test_pipeline_meta_fields(self, client, sample_daily_data):
        resp = client.post("/api/pipeline", json={
            "daily_data": sample_daily_data,
            "horizon": 14,
            "include_festivals": False,
        })
        meta = resp.json()["meta"]
        assert meta["horizon"] == 14
        assert meta["engine"] in ("timesfm", "statistical")
        assert "data_days" in meta
        assert meta["data_days"] == 120

    def test_pipeline_empty_data_error(self, client):
        resp = client.post("/api/pipeline", json={
            "daily_data": [],
        })
        assert resp.status_code == 422  # Pydantic validation (min_length=7)

    def test_pipeline_too_few_days(self, client):
        records = [
            {"date": f"2024-01-0{i+1}", "txn_count": 100, "revenue": 5000}
            for i in range(3)
        ]
        resp = client.post("/api/pipeline", json={"daily_data": records})
        assert resp.status_code == 422  # min_length=7

    def test_pipeline_with_merchant_type(self, client, sample_daily_data):
        resp = client.post("/api/pipeline", json={
            "daily_data": sample_daily_data,
            "merchant_type": "kirana",
            "include_festivals": False,
        })
        data = resp.json()
        assert data["summary"]["merchant_type"] == "kirana"

    def test_pipeline_forecast_has_keys(self, client, sample_daily_data):
        resp = client.post("/api/pipeline", json={
            "daily_data": sample_daily_data,
            "horizon": 7,
            "include_festivals": False,
        })
        fc = resp.json()["forecast"]
        for key in ("dates", "mean", "lower_80", "upper_80", "lower_50", "upper_50", "engine"):
            assert key in fc, f"Missing forecast key: {key}"
        assert len(fc["dates"]) == 7


# ── Export Endpoint ──────────────────────────────────────────────────

class TestExportEndpoint:

    def _get_forecast(self, client, sample_daily_data):
        """Helper to get a forecast result for export testing."""
        resp = client.post("/api/forecast", json={
            "daily_data": sample_daily_data,
            "horizon": 7,
        })
        return resp.json()

    def test_export_json(self, client, sample_daily_data):
        fc = self._get_forecast(client, sample_daily_data)
        resp = client.post("/api/export?format=json", json={
            "daily_data": sample_daily_data[:10],
            "forecast": fc,
            "merchant_type": "test",
        })
        assert resp.status_code == 200
        assert "application/json" in resp.headers["content-type"]
        data = json.loads(resp.content)
        assert data["report_type"] == "PulseCast Forecast Report"
        assert data["merchant_type"] == "test"

    def test_export_csv(self, client, sample_daily_data):
        fc = self._get_forecast(client, sample_daily_data)
        resp = client.post("/api/export?format=csv", json={
            "daily_data": sample_daily_data[:10],
            "forecast": fc,
        })
        assert resp.status_code == 200
        assert "text/csv" in resp.headers["content-type"]
        content = resp.content.decode()
        assert "PulseCast Forecast Report" in content
        assert "date,predicted_txns" in content

    def test_export_has_download_header(self, client, sample_daily_data):
        fc = self._get_forecast(client, sample_daily_data)
        resp = client.post("/api/export?format=json", json={
            "daily_data": sample_daily_data[:10],
            "forecast": fc,
        })
        assert "content-disposition" in resp.headers
        assert "attachment" in resp.headers["content-disposition"]


# ── Compare Endpoint ─────────────────────────────────────────────────

class TestCompareEndpoint:

    def test_compare_default_types(self, client):
        resp = client.post("/api/compare", json={
            "merchant_types": ["kirana", "restaurant"],
            "days": 90,
            "horizon": 7,
        })
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["merchants"]) == 2
        assert "comparison" in data
        assert "available_profiles" in data

    def test_compare_single_type(self, client):
        resp = client.post("/api/compare", json={
            "merchant_types": ["pharmacy"],
            "days": 90,
            "horizon": 7,
        })
        assert resp.status_code == 200
        assert len(resp.json()["merchants"]) == 1

    def test_compare_invalid_type(self, client):
        resp = client.post("/api/compare", json={
            "merchant_types": ["nonexistent_type"],
            "days": 90,
            "horizon": 7,
        })
        assert resp.status_code == 400

    def test_compare_merchant_results_have_fields(self, client):
        resp = client.post("/api/compare", json={
            "merchant_types": ["kirana"],
            "days": 90,
            "horizon": 7,
        })
        merchant = resp.json()["merchants"][0]
        assert merchant["merchant_type"] == "kirana"
        assert "summary" in merchant
        assert "forecast_summary" in merchant
        assert "forecast_dates" in merchant
        assert "forecast_mean" in merchant

    def test_compare_rankings(self, client):
        resp = client.post("/api/compare", json={
            "merchant_types": ["kirana", "restaurant", "pharmacy"],
            "days": 90,
            "horizon": 7,
        })
        data = resp.json()
        comparison = data["comparison"]
        assert "highest_volume" in comparison
        assert "rankings" in comparison


# ── Upload Endpoint ──────────────────────────────────────────────────

class TestUploadEndpoint:

    def test_upload_csv(self, client):
        csv_content = "Date,Amount,Status\n"
        for i in range(30):
            d = date.today() - timedelta(days=30 - i)
            csv_content += f"{d.isoformat()},{100 + i * 10},success\n"

        import io
        resp = client.post(
            "/api/upload-csv",
            files={"file": ("test.csv", io.BytesIO(csv_content.encode()), "text/csv")},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "summary" in data
        assert "daily_data" in data

    def test_upload_non_csv_rejected(self, client):
        import io
        resp = client.post(
            "/api/upload-csv",
            files={"file": ("test.txt", io.BytesIO(b"hello"), "text/plain")},
        )
        assert resp.status_code == 400


# ── Festivals Endpoint ───────────────────────────────────────────────

class TestFestivalsEndpoint:

    def test_festivals_year_valid(self, client):
        resp = client.get(f"/api/festivals/{date.today().year}")
        assert resp.status_code == 200
        data = resp.json()
        assert "year" in data
        assert "festivals" in data
        assert "source" in data

    def test_festivals_year_out_of_range(self, client):
        resp = client.get("/api/festivals/2019")
        assert resp.status_code == 422  # ge=2020 constraint


# ── OpenAPI / Docs ───────────────────────────────────────────────────

class TestOpenAPI:

    def test_openapi_json_available(self, client):
        resp = client.get("/openapi.json")
        assert resp.status_code == 200
        schema = resp.json()
        assert schema["info"]["title"] == "PulseCast"
        assert schema["info"]["version"] == "2.0.0"

    def test_docs_page_available(self, client):
        resp = client.get("/docs")
        assert resp.status_code == 200

    def test_redoc_page_available(self, client):
        resp = client.get("/redoc")
        assert resp.status_code == 200

    def test_openapi_has_all_endpoints(self, client):
        resp = client.get("/openapi.json")
        paths = resp.json()["paths"]
        expected = [
            "/api/pipeline", "/api/upload-csv", "/api/forecast",
            "/api/insights", "/api/demo", "/api/compare",
            "/api/export", "/api/health", "/api/cache/clear",
        ]
        for endpoint in expected:
            assert endpoint in paths, f"Missing endpoint: {endpoint}"

    def test_openapi_has_tags(self, client):
        resp = client.get("/openapi.json")
        tags = [t["name"] for t in resp.json().get("tags", [])]
        for tag in ["Pipeline", "Forecast", "Insights", "Compare", "Export"]:
            assert tag in tags, f"Missing tag: {tag}"
