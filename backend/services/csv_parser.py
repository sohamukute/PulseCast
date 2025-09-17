"""
CSV Auto-Detect Parser — handles PhonePe, Paytm, GPay, and generic UPI exports.

Strategy:
1. Sniff delimiter (comma, tab, semicolon, pipe)
2. Fuzzy-match column names to canonical: date, amount, status
3. Filter SUCCESS-only transactions
4. Aggregate to daily (date, txn_count, revenue)
"""

from __future__ import annotations

import csv
import io
import logging
import re
from datetime import datetime
from typing import TextIO

import pandas as pd

logger = logging.getLogger("pulsecast.csv_parser")

# ── Column name patterns (regex, case-insensitive) ──────────────────

_DATE_PATTERNS = [
    r"date",
    r"time(?:stamp)?",
    r"txn.?date",
    r"transaction.?date",
    r"created.?at",
    r"completed.?at",
    r"payment.?date",
]

_AMOUNT_PATTERNS = [
    r"amount",
    r"value",
    r"txn.?amount",
    r"transaction.?amount",
    r"payment.?amount",
    r"debit",
    r"credit",
    r"total",
    r"paid",
    r"price",
]

_STATUS_PATTERNS = [
    r"status",
    r"txn.?status",
    r"transaction.?status",
    r"payment.?status",
    r"state",
    r"result",
]

# Which status values mean "successful"
_SUCCESS_VALUES = {
    "success",
    "successful",
    "completed",
    "complete",
    "paid",
    "approved",
    "settled",
    "credited",
    "done",
}

# Common date formats to try when parsing
_DATE_FORMATS = [
    "%Y-%m-%d",
    "%d-%m-%Y",
    "%d/%m/%Y",
    "%Y/%m/%d",
    "%m/%d/%Y",
    "%d-%b-%Y",
    "%d %b %Y",
    "%Y-%m-%d %H:%M:%S",
    "%d-%m-%Y %H:%M:%S",
    "%d/%m/%Y %H:%M:%S",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%dT%H:%M:%SZ",
    "%d-%m-%Y %H:%M",
    "%Y-%m-%d %H:%M",
]


class CSVParser:
    """Auto-detect CSV format and parse UPI transaction exports."""

    def parse(self, source: TextIO) -> pd.DataFrame:
        """
        Parse a CSV file → daily aggregated DataFrame.

        Returns:
            DataFrame with columns: date (datetime.date), txn_count (int), revenue (float)
        """
        raw_text = source.read()
        if not raw_text.strip():
            raise ValueError("CSV file is empty")

        # Step 1: Sniff delimiter
        delimiter = self._sniff_delimiter(raw_text)
        logger.info("Detected delimiter: %r", delimiter)

        # Step 2: Read into DataFrame
        df = pd.read_csv(io.StringIO(raw_text), delimiter=delimiter, dtype=str, on_bad_lines="skip")

        if df.empty or len(df.columns) < 2:
            raise ValueError("CSV has too few columns or no data rows")

        # Clean column names
        df.columns = [str(c).strip() for c in df.columns]
        logger.info("Columns found: %s", list(df.columns))

        # Step 3: Fuzzy-map columns
        date_col = self._match_column(df.columns, _DATE_PATTERNS, "date")
        amount_col = self._match_column(df.columns, _AMOUNT_PATTERNS, "amount")
        status_col = self._match_column(df.columns, _STATUS_PATTERNS, "status")

        if date_col is None:
            raise ValueError(
                f"Could not auto-detect a date column. Found columns: {list(df.columns)}. "
                "Expected something like 'Date', 'Timestamp', 'Txn Date', etc."
            )
        if amount_col is None:
            raise ValueError(
                f"Could not auto-detect an amount column. Found columns: {list(df.columns)}. "
                "Expected something like 'Amount', 'Value', 'Txn Amount', etc."
            )

        logger.info("Mapped → date=%s, amount=%s, status=%s", date_col, amount_col, status_col)

        # Step 4: Parse date column
        df["_parsed_date"] = self._parse_dates(df[date_col])
        n_before = len(df)
        df = df.dropna(subset=["_parsed_date"])
        if df.empty:
            raise ValueError(f"Could not parse any dates from column '{date_col}'")
        logger.info("Parsed %d/%d dates successfully", len(df), n_before)

        # Step 5: Parse amount column
        df["_parsed_amount"] = self._parse_amounts(df[amount_col])
        df = df.dropna(subset=["_parsed_amount"])
        if df.empty:
            raise ValueError(f"No valid amounts found in column '{amount_col}'")

        # Step 6: Filter for successful transactions only
        if status_col is not None:
            n_before_filter = len(df)
            df["_status_lower"] = df[status_col].str.strip().str.lower()
            df = df[df["_status_lower"].isin(_SUCCESS_VALUES)]
            logger.info("Filtered SUCCESS: %d/%d rows", len(df), n_before_filter)
            if df.empty:
                raise ValueError(
                    f"No successful transactions found. Unique statuses: "
                    f"{df['_status_lower'].unique().tolist() if not df.empty else 'N/A'}"
                )
        else:
            logger.info("No status column found — assuming all transactions are successful")

        # Step 7: Aggregate to daily
        daily = (
            df.groupby(df["_parsed_date"].dt.date)
            .agg(txn_count=("_parsed_amount", "count"), revenue=("_parsed_amount", "sum"))
            .reset_index()
        )
        daily.columns = ["date", "txn_count", "revenue"]
        daily["date"] = pd.to_datetime(daily["date"])
        daily = daily.sort_values("date").reset_index(drop=True)

        # Fill missing dates with zero
        full_range = pd.date_range(daily["date"].min(), daily["date"].max(), freq="D")
        daily = daily.set_index("date").reindex(full_range, fill_value=0).reset_index()
        daily.columns = ["date", "txn_count", "revenue"]
        daily["txn_count"] = daily["txn_count"].astype(int)
        daily["revenue"] = daily["revenue"].astype(float).round(2)

        logger.info("Final daily data: %d days, total txns=%d", len(daily), daily["txn_count"].sum())
        return daily

    # ── Private helpers ──────────────────────────────────────────────

    @staticmethod
    def _sniff_delimiter(text: str) -> str:
        """Detect CSV delimiter via csv.Sniffer, with fallback to comma."""
        try:
            # Use first 10 lines for sniffing
            sample = "\n".join(text.strip().split("\n")[:10])
            dialect = csv.Sniffer().sniff(sample, delimiters=",\t;|")
            return dialect.delimiter
        except csv.Error:
            return ","

    @staticmethod
    def _match_column(
        columns: pd.Index, patterns: list[str], label: str
    ) -> str | None:
        """Fuzzy-match a column name against a list of regex patterns."""
        for col in columns:
            col_clean = col.strip().lower()
            for pat in patterns:
                if re.search(pat, col_clean, re.IGNORECASE):
                    return col
        return None

    @staticmethod
    def _parse_dates(series: pd.Series) -> pd.Series:
        """Try multiple date formats, return parsed Series."""
        # Try specific formats first (most reliable)
        best_result = None
        best_count = 0
        for fmt in _DATE_FORMATS:
            try:
                parsed = pd.to_datetime(series, format=fmt, errors="coerce")
                valid = parsed.notna().sum()
                if valid > best_count:
                    best_count = valid
                    best_result = parsed
            except Exception:
                continue

        if best_result is not None and best_count > len(series) * 0.5:
            return best_result

        # Fallback: try pandas auto-detect without dayfirst (handles ISO)
        try:
            result = pd.to_datetime(series, errors="coerce")
            if result.notna().sum() > len(series) * 0.5:
                return result
        except Exception:
            pass

        # Fallback: try with dayfirst for Indian formats
        try:
            result = pd.to_datetime(series, dayfirst=True, errors="coerce")
            if result.notna().sum() > len(series) * 0.5:
                return result
        except Exception:
            pass

        # Return best we found (even if < 50%)
        if best_result is not None and best_count > 0:
            return best_result

        return pd.to_datetime(series, errors="coerce")

    @staticmethod
    def _parse_amounts(series: pd.Series) -> pd.Series:
        """Parse amount strings to float, handling ₹ signs, commas, etc."""
        cleaned = series.astype(str).str.replace(r"[₹$,\s]", "", regex=True)
        # Handle parenthetical negatives: (100) → -100
        cleaned = cleaned.str.replace(r"^\((.*)\)$", r"-\1", regex=True)
        return pd.to_numeric(cleaned, errors="coerce").abs()  # Always positive for revenue
