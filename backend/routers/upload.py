"""
/api/upload-csv — CSV upload + auto-detect + parse.
"""

from __future__ import annotations

import io
import logging

from fastapi import APIRouter, File, HTTPException, UploadFile

from backend.services.csv_parser import CSVParser

logger = logging.getLogger("pulsecast.upload")

router = APIRouter()


@router.post("/upload-csv")
async def upload_csv(file: UploadFile = File(...)):
    """
    Upload a CSV, auto-detect format (PhonePe / Paytm / GPay / generic UPI export),
    parse → aggregate to daily (date, txn_count, revenue).
    Returns summary stats + the parsed daily data.
    """
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Only .csv files are accepted")

    try:
        raw = await file.read()
        text = raw.decode("utf-8", errors="replace")
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to read file: {exc}")

    parser = CSVParser()
    try:
        daily_df = parser.parse(io.StringIO(text))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    records = daily_df.to_dict(orient="records")
    # Convert dates to ISO strings
    for r in records:
        r["date"] = r["date"].isoformat() if hasattr(r["date"], "isoformat") else str(r["date"])

    summary = {
        "total_days": len(records),
        "date_range": {
            "start": records[0]["date"] if records else None,
            "end": records[-1]["date"] if records else None,
        },
        "total_transactions": int(daily_df["txn_count"].sum()),
        "total_revenue": round(float(daily_df["revenue"].sum()), 2),
        "avg_daily_txns": round(float(daily_df["txn_count"].mean()), 1),
        "avg_daily_revenue": round(float(daily_df["revenue"].mean()), 2),
    }

    return {"summary": summary, "daily_data": records}
