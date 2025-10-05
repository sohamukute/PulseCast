"""
PulseCast — Full End-to-End Live Backend Tests
===============================================
Tests every endpoint against a running uvicorn server at http://127.0.0.1:8000.

Run:  python3 -m pytest tests/test_e2e_live.py -v --tb=short

Covers:
  1.  GET  /api/health
  2.  POST /api/cache/clear
  3.  GET  /api/demo  (all 5 merchant types)
  4.  POST /api/forecast
  5.  POST /api/insights
  6.  POST /api/insights/surges
  7.  POST /api/insights/savings
  8.  POST /api/insights/alerts
  9.  POST /api/pipeline
  10. POST /api/compare
  11. POST /api/export?format=json
  12. POST /api/export?format=csv
  13. POST /api/upload-csv
  14. GET  /api/festivals/{year}
  15. GET  /openapi.json
  16. GET  /docs  (Swagger UI)
  17. Error handling: validation, 404, rate-limit headers
  18. Middleware: timing headers, request ID, structured logs
  19. Cache: miss → hit round-trip
  20. Cross-endpoint data flow: demo → forecast → insights → export
"""

import csv
import datetime
import io
import json
import time

import pytest
import requests

BASE = "http://127.0.0.1:8000"
API = f"{BASE}/api"

MERCHANT_TYPES = ["kirana", "restaurant", "pharmacy", "general"]


# ──────────────────────────────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────────────────────────────

def _get(path, **kwargs):
    """GET helper with timeout."""
    return requests.get(f"{API}/{path}", timeout=30, **kwargs)


def _post(path, **kwargs):
    """POST helper with timeout."""
    return requests.post(f"{API}/{path}", timeout=30, **kwargs)


def _demo_data(merchant_type="kirana", days=120):
    """Get demo data for a merchant type."""
    r = _get(f"demo?merchant_type={merchant_type}&days={days}")
    assert r.status_code == 200, f"Demo failed: {r.text}"
    return r.json()


def _make_upload_csv(rows=120):
    """Create a valid UPI-style CSV with date,amount,status columns."""
    lines = ["date,amount,status"]
    base = datetime.date(2025, 6, 1)
    for i in range(rows):
        d = base + datetime.timedelta(days=i)
        amt = 5000 + i * 100
        lines.append(f"{d.isoformat()},{amt},SUCCESS")
    return "\n".join(lines)


# ──────────────────────────────────────────────────────────────────────
# 1. Health & Infrastructure
# ──────────────────────────────────────────────────────────────────────

class TestHealth:
    def test_health_returns_200(self):
        r = _get("health")
        assert r.status_code == 200

    def test_health_structure(self):
        d = _get("health").json()
        assert d["status"] == "healthy"
        assert d["version"] == "2.0.0"
        assert "uptime_seconds" in d
        assert isinstance(d["uptime_seconds"], (int, float))
        assert d["uptime_seconds"] > 0

    def test_health_config(self):
        cfg = _get("health").json()["config"]
        assert cfg["forecast_horizon"] == 30
        assert cfg["country"] == "IN"
        assert cfg["history_min_days"] == 90
        assert cfg["history_max_days"] == 365
        assert cfg["surge_z_threshold"] == 2.0

    def test_health_engines(self):
        eng = _get("health").json()["engines"]
        assert eng["statistical_available"] is True
        assert "model_name" in eng

    def test_health_cache_section(self):
        c = _get("health").json()["cache"]
        for key in ("size", "max_size", "ttl_seconds", "hits", "misses",
                     "evictions", "hit_rate_pct"):
            assert key in c, f"Missing cache key: {key}"
        assert c["max_size"] == 256
        assert c["ttl_seconds"] == 86400

    def test_health_environment(self):
        env = _get("health").json()["environment"]
        assert env["python"].startswith("3.")
        assert env["platform"] == "Linux"
        assert env["arch"] in ("x86_64", "aarch64")


class TestCacheClear:
    def test_cache_clear_returns_200(self):
        r = _post("cache/clear")
        assert r.status_code == 200

    def test_cache_clear_response(self):
        d = _post("cache/clear").json()
        assert d["status"] == "ok"
        assert isinstance(d["cleared"], int)
        assert d["cleared"] >= 0


# ──────────────────────────────────────────────────────────────────────
# 2. Middleware Verification
# ──────────────────────────────────────────────────────────────────────

class TestMiddleware:
    def test_timing_header(self):
        r = _get("health")
        assert "x-process-time" in r.headers
        raw = r.headers["x-process-time"]
        # Format is e.g. '0.56ms' — strip the 'ms' suffix
        t = float(raw.rstrip("ms"))
        assert t >= 0

    def test_request_id_header(self):
        r = _get("health")
        assert "x-request-id" in r.headers
        rid = r.headers["x-request-id"]
        assert len(rid) == 8  # 8 hex chars

    def test_custom_request_id_forwarded(self):
        r = requests.get(f"{API}/health", headers={"X-Request-ID": "test-1234"},
                         timeout=10)
        assert r.headers["x-request-id"] == "test-1234"

    def test_cors_headers(self):
        r = requests.options(f"{API}/health",
                             headers={"Origin": "http://localhost:8501",
                                      "Access-Control-Request-Method": "GET"},
                             timeout=10)
        assert "access-control-allow-origin" in r.headers

    def test_rate_limit_headers_present(self):
        r = _get("demo?merchant_type=kirana&days=90")
        assert "x-ratelimit-remaining" in r.headers


# ──────────────────────────────────────────────────────────────────────
# 3. Demo Endpoint — All Merchant Types
# ──────────────────────────────────────────────────────────────────────

class TestDemo:
    @pytest.mark.parametrize("mtype", MERCHANT_TYPES)
    def test_demo_merchant_type(self, mtype):
        r = _get(f"demo?merchant_type={mtype}&days=90")
        assert r.status_code == 200
        d = r.json()
        # Structure checks
        assert "daily_data" in d
        assert "summary" in d
        assert len(d["daily_data"]) == 90
        # Summary checks
        s = d["summary"]
        assert s["total_days"] == 90
        assert s["total_transactions"] > 0
        assert s["total_revenue"] > 0
        assert s["avg_daily_txns"] > 0

    def test_demo_default_type(self):
        r = _get("demo")
        assert r.status_code == 200
        # Default days is 365 per the demo router
        assert len(r.json()["daily_data"]) == 365

    def test_demo_daily_data_structure(self):
        d = _demo_data("kirana", 90)
        row = d["daily_data"][0]
        assert "date" in row
        assert "txn_count" in row
        assert "revenue" in row
        assert isinstance(row["txn_count"], int)
        assert isinstance(row["revenue"], (int, float))

    def test_demo_invalid_merchant_type(self):
        r = _get("demo?merchant_type=invalid_type")
        assert r.status_code == 200  # falls back to default profile


# ──────────────────────────────────────────────────────────────────────
# 4. Forecast Endpoint
# ──────────────────────────────────────────────────────────────────────

class TestForecast:
    def test_forecast_basic(self):
        demo = _demo_data("kirana", 120)
        r = _post("forecast", json={
            "daily_data": demo["daily_data"],
            "horizon": 14,
        })
        assert r.status_code == 200
        fc = r.json()
        assert "dates" in fc
        assert "mean" in fc
        assert "lower_80" in fc
        assert "upper_80" in fc
        assert "engine" in fc
        assert len(fc["dates"]) == 14
        assert len(fc["mean"]) == 14
        assert len(fc["lower_80"]) == 14
        assert len(fc["upper_80"]) == 14

    def test_forecast_different_horizons(self):
        demo = _demo_data("restaurant", 120)
        for h in [7, 14, 30]:
            r = _post("forecast", json={
                "daily_data": demo["daily_data"],
                "horizon": h,
            })
            assert r.status_code == 200
            assert len(r.json()["dates"]) == h

    def test_forecast_values_reasonable(self):
        demo = _demo_data("kirana", 120)
        fc = _post("forecast", json={
            "daily_data": demo["daily_data"],
            "horizon": 7,
        }).json()
        for v in fc["mean"]:
            assert v > 0, "Predicted transactions should be positive"
        for lo, hi in zip(fc["lower_80"], fc["upper_80"]):
            assert lo <= hi, "Lower bound should be <= upper bound"

    def test_forecast_engine_reported(self):
        demo = _demo_data("kirana", 120)
        fc = _post("forecast", json={
            "daily_data": demo["daily_data"],
            "horizon": 7,
        }).json()
        assert fc["engine"] in ("timesfm", "statistical")

    def test_forecast_has_revenue(self):
        demo = _demo_data("kirana", 120)
        fc = _post("forecast", json={
            "daily_data": demo["daily_data"],
            "horizon": 14,
        }).json()
        assert "revenue_mean" in fc
        assert len(fc["revenue_mean"]) == 14
        assert "avg_revenue_per_txn" in fc

    def test_forecast_with_festivals(self):
        demo = _demo_data("kirana", 120)
        r = _post("forecast", json={
            "daily_data": demo["daily_data"],
            "horizon": 14,
            "festivals": [{"name": "Diwali", "date": "2026-03-01", "type": "major"}],
        })
        assert r.status_code == 200
        assert len(r.json()["dates"]) == 14


# ──────────────────────────────────────────────────────────────────────
# 5. Insights Endpoints
# ──────────────────────────────────────────────────────────────────────

class TestInsights:
    @pytest.fixture(autouse=True)
    def setup(self):
        demo = _demo_data("kirana", 120)
        fc = _post("forecast", json={
            "daily_data": demo["daily_data"],
            "horizon": 14,
        }).json()
        self.demo = demo
        self.fc = fc

    def test_full_insights(self):
        r = _post("insights", json={
            "daily_data": self.demo["daily_data"],
            "forecast": self.fc,
        })
        assert r.status_code == 200
        d = r.json()
        assert "surges" in d
        assert "savings" in d
        assert "alerts" in d
        assert "forecast_summary" in d
        assert "basic_stats" in d

    def test_insights_surges(self):
        r = _post("insights/surges", json={
            "daily_data": self.demo["daily_data"],
        })
        assert r.status_code == 200
        d = r.json()
        assert "surges" in d
        assert isinstance(d["surges"], list)

    def test_insights_savings(self):
        r = _post("insights/savings", json={
            "daily_data": self.demo["daily_data"],
            "forecast": self.fc,
        })
        assert r.status_code == 200
        d = r.json()
        assert "total_monthly_savings" in d
        assert "total_annual_savings" in d
        assert "breakdown" in d
        assert d["total_annual_savings"] == pytest.approx(
            d["total_monthly_savings"] * 12, rel=0.01
        )

    def test_insights_alerts(self):
        r = _post("insights/alerts", json={
            "daily_data": self.demo["daily_data"],
            "forecast": self.fc,
        })
        assert r.status_code == 200
        d = r.json()
        assert "alerts" in d
        assert isinstance(d["alerts"], list)
        if d["alerts"]:
            alert = d["alerts"][0]
            assert "type" in alert
            assert "priority" in alert
            assert "message" in alert

    def test_insights_basic_stats(self):
        d = _post("insights", json={
            "daily_data": self.demo["daily_data"],
            "forecast": self.fc,
        }).json()
        stats = d["basic_stats"]
        assert "total_transactions" in stats
        assert "total_revenue" in stats
        assert "avg_daily_txns" in stats


# ──────────────────────────────────────────────────────────────────────
# 6. Pipeline Endpoint (Full Orchestration)
# ──────────────────────────────────────────────────────────────────────

class TestPipeline:
    def test_pipeline_basic(self):
        demo = _demo_data("restaurant", 120)
        r = _post("pipeline", json={
            "daily_data": demo["daily_data"],
            "horizon": 14,
            "include_festivals": False,
            "merchant_type": "restaurant",
        })
        assert r.status_code == 200
        d = r.json()
        # All sections present
        for key in ("summary", "salary_days", "salary_summary", "forecast",
                     "insights", "meta"):
            assert key in d, f"Missing pipeline key: {key}"

    def test_pipeline_forecast_horizon(self):
        demo = _demo_data("kirana", 120)
        for h in [7, 14, 30]:
            d = _post("pipeline", json={
                "daily_data": demo["daily_data"],
                "horizon": h,
                "include_festivals": False,
                "merchant_type": "kirana",
            }).json()
            assert len(d["forecast"]["dates"]) == h

    def test_pipeline_meta(self):
        demo = _demo_data("kirana", 120)
        d = _post("pipeline", json={
            "daily_data": demo["daily_data"],
            "horizon": 14,
            "include_festivals": False,
            "merchant_type": "kirana",
        }).json()
        meta = d["meta"]
        assert meta["engine"] in ("timesfm", "statistical")
        assert meta["horizon"] == 14
        assert meta["data_days"] == 120
        assert "cache_hit" in meta
        assert "festivals_count" in meta

    def test_pipeline_insights_content(self):
        demo = _demo_data("kirana", 120)
        d = _post("pipeline", json={
            "daily_data": demo["daily_data"],
            "horizon": 14,
            "include_festivals": False,
            "merchant_type": "kirana",
        }).json()
        ins = d["insights"]
        assert "surges" in ins
        assert "savings" in ins
        assert "alerts" in ins
        assert "forecast_summary" in ins
        assert isinstance(ins["savings"]["total_monthly_savings"], (int, float))

    def test_pipeline_salary_detection(self):
        demo = _demo_data("kirana", 120)
        d = _post("pipeline", json={
            "daily_data": demo["daily_data"],
            "horizon": 14,
            "include_festivals": False,
            "include_salary_detection": True,
            "merchant_type": "kirana",
        }).json()
        assert isinstance(d["salary_days"], list)
        assert isinstance(d["salary_summary"], dict)

    def test_pipeline_with_cache(self):
        # Clear cache first
        _post("cache/clear")
        demo = _demo_data("kirana", 120)
        payload = {
            "daily_data": demo["daily_data"],
            "horizon": 7,
            "include_festivals": False,
            "merchant_type": "kirana",
            "use_cache": True,
        }
        # First call = cache miss
        r1 = _post("pipeline", json=payload)
        assert r1.status_code == 200

        # Second identical call = should use cache
        r2 = _post("pipeline", json=payload)
        assert r2.status_code == 200
        # Both should produce the same forecast
        f1 = r1.json()["forecast"]["mean"]
        f2 = r2.json()["forecast"]["mean"]
        assert f1 == f2

        # Check cache stats
        stats = _get("health").json()["cache"]
        assert stats["size"] >= 1

    def test_pipeline_all_merchant_types(self):
        for mtype in MERCHANT_TYPES:
            demo = _demo_data(mtype, 100)
            r = _post("pipeline", json={
                "daily_data": demo["daily_data"],
                "horizon": 7,
                "include_festivals": False,
                "merchant_type": mtype,
            })
            assert r.status_code == 200, f"Pipeline failed for {mtype}: {r.text}"
            d = r.json()
            assert len(d["forecast"]["dates"]) == 7


# ──────────────────────────────────────────────────────────────────────
# 7. Compare Endpoint
# ──────────────────────────────────────────────────────────────────────

class TestCompare:
    def test_compare_two_merchants(self):
        r = _post("compare", json={
            "merchant_types": ["kirana", "restaurant"],
            "days": 90,
            "horizon": 7,
        })
        assert r.status_code == 200
        d = r.json()
        assert len(d["merchants"]) == 2
        assert "comparison" in d
        assert "available_profiles" in d

    def test_compare_merchant_data(self):
        d = _post("compare", json={
            "merchant_types": ["kirana", "restaurant"],
            "days": 90,
            "horizon": 7,
        }).json()
        for m in d["merchants"]:
            assert "merchant_type" in m
            assert "summary" in m
            assert "forecast_mean" in m
            assert "forecast_summary" in m
            assert len(m["forecast_mean"]) == 7
            assert m["summary"]["total_days"] == 90
            assert m["summary"]["total_transactions"] > 0

    def test_compare_rankings(self):
        d = _post("compare", json={
            "merchant_types": ["kirana", "restaurant"],
            "days": 90,
            "horizon": 7,
        }).json()
        comp = d["comparison"]
        assert "highest_volume" in comp
        assert "lowest_volume" in comp
        assert "highest_growth" in comp
        assert "rankings" in comp
        assert comp["highest_volume"] in ["kirana", "restaurant"]

    def test_compare_all_available(self):
        """Compare all available profiles."""
        # First discover available profiles from a 2-merchant call
        d = _post("compare", json={
            "merchant_types": ["kirana", "restaurant"],
            "days": 90,
            "horizon": 7,
        }).json()
        available = d["available_profiles"]
        assert len(available) >= 2
        # available_profiles is a dict {name: description} — use keys
        all_types = list(available.keys())
        r = _post("compare", json={
            "merchant_types": all_types,
            "days": 90,
            "horizon": 7,
        })
        assert r.status_code == 200
        assert len(r.json()["merchants"]) == len(all_types)


# ──────────────────────────────────────────────────────────────────────
# 8. Export Endpoint
# ──────────────────────────────────────────────────────────────────────

class TestExport:
    @pytest.fixture(autouse=True)
    def setup(self):
        demo = _demo_data("kirana", 90)
        fc = _post("forecast", json={
            "daily_data": demo["daily_data"],
            "horizon": 7,
        }).json()
        self.demo = demo
        self.fc = fc

    def test_export_json(self):
        r = _post("export?format=json", json={
            "daily_data": self.demo["daily_data"][:10],
            "forecast": self.fc,
            "merchant_type": "kirana",
        })
        assert r.status_code == 200
        assert "attachment" in r.headers.get("content-disposition", "")
        assert ".json" in r.headers.get("content-disposition", "")
        # Validate it's valid JSON
        data = json.loads(r.content)
        assert "report_type" in data
        assert "forecast" in data

    def test_export_csv(self):
        r = _post("export?format=csv", json={
            "daily_data": self.demo["daily_data"][:10],
            "forecast": self.fc,
            "merchant_type": "kirana",
        })
        assert r.status_code == 200
        assert "attachment" in r.headers.get("content-disposition", "")
        assert ".csv" in r.headers.get("content-disposition", "")
        # Validate CSV — skip comment lines (starting with #)
        content = r.content.decode("utf-8")
        data_lines = [line for line in content.splitlines() if not line.startswith("#") and line.strip()]
        reader = csv.reader(io.StringIO("\n".join(data_lines)))
        rows = list(reader)
        assert len(rows) > 1  # header + data rows
        header = rows[0]
        assert len(header) >= 2

    def test_export_json_with_insights(self):
        ins = _post("insights", json={
            "daily_data": self.demo["daily_data"],
            "forecast": self.fc,
        }).json()
        r = _post("export?format=json", json={
            "daily_data": self.demo["daily_data"][:5],
            "forecast": self.fc,
            "insights": ins,
            "merchant_type": "kirana",
        })
        assert r.status_code == 200
        data = json.loads(r.content)
        assert "insights" in data

    def test_export_json_with_summary(self):
        r = _post("export?format=json", json={
            "daily_data": self.demo["daily_data"][:5],
            "forecast": self.fc,
            "summary": self.demo["summary"],
            "merchant_type": "kirana",
        })
        assert r.status_code == 200
        data = json.loads(r.content)
        assert "summary" in data


# ──────────────────────────────────────────────────────────────────────
# 9. Upload CSV Endpoint
# ──────────────────────────────────────────────────────────────────────

class TestUploadCSV:
    def test_upload_valid_csv(self):
        csv_content = _make_upload_csv(120)
        files = {"file": ("test_data.csv", csv_content, "text/csv")}
        r = requests.post(f"{API}/upload-csv", files=files, timeout=30)
        assert r.status_code == 200
        d = r.json()
        assert "daily_data" in d
        assert "summary" in d
        assert len(d["daily_data"]) == 120
        # Verify daily_data structure
        row = d["daily_data"][0]
        assert "date" in row
        assert "txn_count" in row
        assert "revenue" in row

    def test_upload_minimal_csv(self):
        csv_content = _make_upload_csv(30)
        files = {"file": ("small.csv", csv_content, "text/csv")}
        r = requests.post(f"{API}/upload-csv", files=files, timeout=30)
        assert r.status_code == 200
        assert len(r.json()["daily_data"]) == 30


# ──────────────────────────────────────────────────────────────────────
# 10. Festivals Endpoint
# ──────────────────────────────────────────────────────────────────────

class TestFestivals:
    def test_festivals_returns_list(self):
        r = _get("festivals/2026")
        assert r.status_code == 200
        d = r.json()
        assert "festivals" in d
        assert isinstance(d["festivals"], list)
        assert "source" in d

    def test_festivals_different_years(self):
        for year in [2024, 2025, 2026]:
            r = _get(f"festivals/{year}")
            assert r.status_code == 200
            assert "year" in r.json()


# ──────────────────────────────────────────────────────────────────────
# 11. OpenAPI / Docs
# ──────────────────────────────────────────────────────────────────────

class TestOpenAPI:
    def test_openapi_schema(self):
        r = requests.get(f"{BASE}/openapi.json", timeout=10)
        assert r.status_code == 200
        d = r.json()
        assert d["info"]["title"] == "PulseCast"
        assert d["info"]["version"] == "2.0.0"

    def test_openapi_paths_count(self):
        d = requests.get(f"{BASE}/openapi.json", timeout=10).json()
        assert len(d["paths"]) >= 13

    def test_openapi_tags(self):
        d = requests.get(f"{BASE}/openapi.json", timeout=10).json()
        tag_names = [t["name"] for t in d.get("tags", [])]
        for expected in ("Pipeline", "Forecast", "Insights", "Compare",
                         "Export", "Health", "Demo"):
            assert expected in tag_names, f"Missing tag: {expected}"

    def test_swagger_ui_available(self):
        r = requests.get(f"{BASE}/docs", timeout=10, allow_redirects=True)
        assert r.status_code == 200
        assert "swagger" in r.text.lower() or "openapi" in r.text.lower()

    def test_redoc_available(self):
        r = requests.get(f"{BASE}/redoc", timeout=10, allow_redirects=True)
        assert r.status_code == 200


# ──────────────────────────────────────────────────────────────────────
# 12. Error Handling
# ──────────────────────────────────────────────────────────────────────

class TestErrorHandling:
    def test_404_for_unknown_route(self):
        r = requests.get(f"{API}/nonexistent", timeout=10)
        assert r.status_code == 404

    def test_validation_error_bad_forecast_body(self):
        r = _post("forecast", json={"bad_field": True})
        assert r.status_code == 422
        d = r.json()
        assert "detail" in d

    def test_validation_error_empty_body(self):
        r = _post("pipeline", json={})
        assert r.status_code == 422

    def test_export_invalid_format(self):
        demo = _demo_data("kirana", 90)
        fc = _post("forecast", json={
            "daily_data": demo["daily_data"],
            "horizon": 7,
        }).json()
        r = _post("export?format=xml", json={
            "daily_data": demo["daily_data"][:5],
            "forecast": fc,
            "merchant_type": "kirana",
        })
        assert r.status_code == 422

    def test_upload_non_csv_rejected(self):
        files = {"file": ("data.txt", "not csv data", "text/plain")}
        r = requests.post(f"{API}/upload-csv", files=files, timeout=10)
        assert r.status_code == 400

    def test_upload_bad_csv_format(self):
        files = {"file": ("bad.csv", "col1,col2\n1,2\n3,4", "text/csv")}
        r = requests.post(f"{API}/upload-csv", files=files, timeout=10)
        assert r.status_code == 422


# ──────────────────────────────────────────────────────────────────────
# 13. Full Data Flow: Demo → Forecast → Insights → Pipeline → Export
# ──────────────────────────────────────────────────────────────────────

class TestFullDataFlow:
    """Tests the complete round-trip through all major endpoints."""

    def test_kirana_full_flow(self):
        """Complete flow for a kirana merchant."""
        # Step 1: Get demo data
        demo = _demo_data("kirana", 120)
        assert len(demo["daily_data"]) == 120
        assert demo["summary"]["total_transactions"] > 0

        # Step 2: Run forecast
        fc = _post("forecast", json={
            "daily_data": demo["daily_data"],
            "horizon": 14,
        }).json()
        assert len(fc["dates"]) == 14
        assert all(v > 0 for v in fc["mean"])

        # Step 3: Get full insights
        ins = _post("insights", json={
            "daily_data": demo["daily_data"],
            "forecast": fc,
        }).json()
        assert "surges" in ins
        assert "savings" in ins
        assert "alerts" in ins
        assert ins["savings"]["total_monthly_savings"] >= 0

        # Step 4: Export as JSON
        export_json = _post("export?format=json", json={
            "daily_data": demo["daily_data"][:10],
            "forecast": fc,
            "insights": ins,
            "summary": demo["summary"],
            "merchant_type": "kirana",
        })
        assert export_json.status_code == 200
        report = json.loads(export_json.content)
        assert "report_type" in report

        # Step 5: Export as CSV
        export_csv = _post("export?format=csv", json={
            "daily_data": demo["daily_data"][:10],
            "forecast": fc,
            "merchant_type": "kirana",
        })
        assert export_csv.status_code == 200
        csv_text = export_csv.content.decode()
        assert len(csv_text) > 0

    def test_restaurant_pipeline_flow(self):
        """Pipeline orchestration for restaurant merchant."""
        demo = _demo_data("restaurant", 120)

        # Pipeline does everything in one call
        p = _post("pipeline", json={
            "daily_data": demo["daily_data"],
            "horizon": 14,
            "include_festivals": False,
            "include_salary_detection": True,
            "merchant_type": "restaurant",
        }).json()

        # Verify all sections
        assert p["meta"]["engine"] in ("timesfm", "statistical")
        assert p["meta"]["data_days"] == 120
        assert len(p["forecast"]["dates"]) == 14
        assert p["insights"]["savings"]["total_monthly_savings"] >= 0
        assert isinstance(p["salary_days"], list)

        # Now export the pipeline results
        export = _post("export?format=json", json={
            "daily_data": demo["daily_data"][:10],
            "forecast": p["forecast"],
            "insights": p["insights"],
            "summary": p["summary"],
            "merchant_type": "restaurant",
        })
        assert export.status_code == 200

    def test_comparison_then_individual_pipelines(self):
        """Compare merchants, then run individual pipelines."""
        # Step 1: Compare (use only valid compare profiles)
        comp = _post("compare", json={
            "merchant_types": ["kirana", "restaurant"],
            "days": 90,
            "horizon": 7,
        }).json()
        assert len(comp["merchants"]) == 2
        winner = comp["comparison"]["highest_volume"]
        assert winner in ["kirana", "restaurant"]

        # Step 2: Run pipeline for the winner
        demo = _demo_data(winner, 120)
        p = _post("pipeline", json={
            "daily_data": demo["daily_data"],
            "horizon": 14,
            "include_festivals": False,
            "merchant_type": winner,
        }).json()
        assert len(p["forecast"]["dates"]) == 14

    def test_upload_csv_then_pipeline(self):
        """Upload CSV data, then run through pipeline."""
        csv_content = _make_upload_csv(120)

        # Upload
        files = {"file": ("merchant.csv", csv_content, "text/csv")}
        upload = requests.post(f"{API}/upload-csv", files=files, timeout=30).json()
        assert len(upload["daily_data"]) == 120

        # Pipeline
        p = _post("pipeline", json={
            "daily_data": upload["daily_data"],
            "horizon": 14,
            "include_festivals": False,
            "merchant_type": "kirana",
        }).json()
        assert len(p["forecast"]["dates"]) == 14
        assert p["meta"]["data_days"] == 120


# ──────────────────────────────────────────────────────────────────────
# 14. Cache Round-Trip
# ──────────────────────────────────────────────────────────────────────

class TestCacheRoundTrip:
    def test_cache_miss_then_hit(self):
        """Verify forecast caching works end-to-end."""
        # Clear
        _post("cache/clear")
        h1 = _get("health").json()["cache"]
        assert h1["size"] == 0

        # First pipeline call → miss
        demo = _demo_data("kirana", 120)
        payload = {
            "daily_data": demo["daily_data"],
            "horizon": 7,
            "include_festivals": False,
            "merchant_type": "kirana",
            "use_cache": True,
        }
        r1 = _post("pipeline", json=payload)
        assert r1.status_code == 200

        h2 = _get("health").json()["cache"]
        assert h2["size"] >= 1
        assert h2["misses"] >= 1

        # Second identical call → should be cached
        r2 = _post("pipeline", json=payload)
        assert r2.status_code == 200
        assert r1.json()["forecast"]["mean"] == r2.json()["forecast"]["mean"]

        h3 = _get("health").json()["cache"]
        assert h3["hits"] >= 1

        # Clear and verify
        _post("cache/clear")
        h4 = _get("health").json()["cache"]
        assert h4["size"] == 0


# ──────────────────────────────────────────────────────────────────────
# 15. Performance / Timing
# ──────────────────────────────────────────────────────────────────────

class TestPerformance:
    def test_health_is_fast(self):
        """Health endpoint should respond in < 500ms."""
        start = time.time()
        r = _get("health")
        elapsed = time.time() - start
        assert r.status_code == 200
        assert elapsed < 0.5, f"Health took {elapsed:.3f}s"

    def test_demo_under_5s(self):
        """Demo generation should complete in < 5s."""
        start = time.time()
        r = _get("demo?merchant_type=kirana&days=120")
        elapsed = time.time() - start
        assert r.status_code == 200
        assert elapsed < 5.0, f"Demo took {elapsed:.3f}s"

    def test_forecast_under_5s(self):
        """Forecast should complete in < 5s."""
        demo = _demo_data("kirana", 120)
        start = time.time()
        r = _post("forecast", json={
            "daily_data": demo["daily_data"],
            "horizon": 14,
        })
        elapsed = time.time() - start
        assert r.status_code == 200
        assert elapsed < 5.0, f"Forecast took {elapsed:.3f}s"

    def test_pipeline_under_10s(self):
        """Full pipeline should complete in < 10s."""
        demo = _demo_data("kirana", 120)
        start = time.time()
        r = _post("pipeline", json={
            "daily_data": demo["daily_data"],
            "horizon": 14,
            "include_festivals": False,
            "merchant_type": "kirana",
        })
        elapsed = time.time() - start
        assert r.status_code == 200
        assert elapsed < 10.0, f"Pipeline took {elapsed:.3f}s"


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
