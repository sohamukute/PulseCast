"""
/api/export — Download forecast + insights as JSON or CSV report.

Supports:
  - JSON: complete structured report
  - CSV: tabular forecast data with summary header
"""

from __future__ import annotations

import csv
import io
import json
import logging
from datetime import datetime

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

router = APIRouter()
logger = logging.getLogger("pulsecast.export")


class ExportRequest(BaseModel):
    """Data to export — typically from a pipeline or forecast result."""
    daily_data: list[dict] = Field(..., description="Historical daily records")
    forecast: dict = Field(..., description="Forecast result from /api/forecast or /api/pipeline")
    insights: dict | None = Field(default=None, description="BI insights from /api/insights")
    summary: dict | None = Field(default=None, description="Data summary")
    merchant_type: str | None = Field(default=None, description="Merchant type label")


@router.post("/export")
async def export_report(
    req: ExportRequest,
    format: str = Query("json", pattern="^(json|csv)$", description="Export format: json or csv"),
):
    """
    Export forecast + insights as downloadable report.

    Formats:
      - **json**: Complete structured report with all data
      - **csv**: Tabular forecast data (dates, mean, bounds, revenue)
    """
    timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    merchant_label = req.merchant_type or "merchant"

    if format == "json":
        return _export_json(req, timestamp, merchant_label)
    else:
        return _export_csv(req, timestamp, merchant_label)


def _export_json(req: ExportRequest, timestamp: str, merchant_label: str) -> StreamingResponse:
    """Generate JSON report."""
    report = {
        "report_type": "PulseCast Forecast Report",
        "generated_at": datetime.utcnow().isoformat() + "Z",
        "merchant_type": merchant_label,
        "summary": req.summary or {},
        "historical_data": {
            "days": len(req.daily_data),
            "records": req.daily_data,
        },
        "forecast": req.forecast,
        "insights": req.insights or {},
    }

    content = json.dumps(report, indent=2, default=str)
    filename = f"pulsecast_{merchant_label}_{timestamp}.json"

    return StreamingResponse(
        iter([content]),
        media_type="application/json",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Content-Length": str(len(content)),
        },
    )


def _export_csv(req: ExportRequest, timestamp: str, merchant_label: str) -> StreamingResponse:
    """Generate CSV report with forecast data."""
    output = io.StringIO()
    writer = csv.writer(output)

    # Header comment rows
    writer.writerow(["# PulseCast Forecast Report"])
    writer.writerow([f"# Generated: {datetime.utcnow().isoformat()}Z"])
    writer.writerow([f"# Merchant: {merchant_label}"])
    writer.writerow([f"# Engine: {req.forecast.get('engine', 'unknown')}"])
    writer.writerow([f"# Holiday Adjusted: {req.forecast.get('holiday_adjusted', False)}"])
    writer.writerow([])

    # Summary section
    if req.summary:
        writer.writerow(["# --- Summary ---"])
        for k, v in req.summary.items():
            if not isinstance(v, (dict, list)):
                writer.writerow([f"# {k}: {v}"])
        writer.writerow([])

    # Forecast table
    fc = req.forecast
    dates = fc.get("dates", [])
    means = fc.get("mean", [])
    lower_80 = fc.get("lower_80", [])
    upper_80 = fc.get("upper_80", [])
    lower_50 = fc.get("lower_50", [])
    upper_50 = fc.get("upper_50", [])
    rev_mean = fc.get("revenue_mean", [])

    writer.writerow(["date", "predicted_txns", "lower_80", "upper_80", "lower_50", "upper_50", "predicted_revenue"])

    for i in range(len(dates)):
        writer.writerow([
            dates[i] if i < len(dates) else "",
            means[i] if i < len(means) else "",
            lower_80[i] if i < len(lower_80) else "",
            upper_80[i] if i < len(upper_80) else "",
            lower_50[i] if i < len(lower_50) else "",
            upper_50[i] if i < len(upper_50) else "",
            rev_mean[i] if i < len(rev_mean) else "",
        ])

    # Historical data section
    writer.writerow([])
    writer.writerow(["# --- Historical Data ---"])
    writer.writerow(["date", "txn_count", "revenue"])
    for r in req.daily_data:
        writer.writerow([r.get("date", ""), r.get("txn_count", 0), r.get("revenue", 0)])

    # Savings section
    if req.insights and "savings" in req.insights:
        savings = req.insights["savings"]
        writer.writerow([])
        writer.writerow(["# --- Savings Estimate ---"])
        writer.writerow([f"# Total Monthly Savings: {savings.get('total_monthly_savings', 0)}"])
        writer.writerow([f"# Total Annual Savings: {savings.get('total_annual_savings', 0)}"])
        if "breakdown" in savings:
            for cat, detail in savings["breakdown"].items():
                writer.writerow([f"# {cat}: {detail.get('monthly', 0)}/month — {detail.get('description', '')}"])

    # Alerts section
    if req.insights and "alerts" in req.insights:
        alerts = req.insights["alerts"]
        writer.writerow([])
        writer.writerow(["# --- Alerts ---"])
        for alert in alerts:
            writer.writerow([f"# [{alert.get('priority', 'low').upper()}] {alert.get('message', '')}"])

    content = output.getvalue()
    filename = f"pulsecast_{merchant_label}_{timestamp}.csv"

    return StreamingResponse(
        iter([content]),
        media_type="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Content-Length": str(len(content.encode())),
        },
    )
