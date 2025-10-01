"""
Tests for CSV auto-detect parser.
"""

import io
import pytest
import pandas as pd

from backend.services.csv_parser import CSVParser


@pytest.fixture
def parser():
    return CSVParser()


class TestCSVParser:
    """Test suite for CSV auto-detect and parse."""

    def test_basic_csv_parsing(self, parser):
        """Basic CSV with standard columns."""
        csv_text = """Date,Amount,Status
2025-01-01,100.50,Success
2025-01-01,200.00,Success
2025-01-02,150.00,Success
2025-01-02,50.00,Failed
2025-01-03,300.00,Success
"""
        result = parser.parse(io.StringIO(csv_text))

        assert isinstance(result, pd.DataFrame)
        assert list(result.columns) == ["date", "txn_count", "revenue"]
        assert len(result) == 3  # 3 unique dates
        # Jan 1: 2 success txns = 100.50 + 200.00
        assert result.loc[result["date"] == pd.Timestamp("2025-01-01"), "txn_count"].values[0] == 2
        assert abs(result.loc[result["date"] == pd.Timestamp("2025-01-01"), "revenue"].values[0] - 300.50) < 0.01
        # Jan 2: 1 success (Failed filtered out)
        assert result.loc[result["date"] == pd.Timestamp("2025-01-02"), "txn_count"].values[0] == 1

    def test_phonepe_format(self, parser):
        """PhonePe-style export with different column names."""
        csv_text = """Transaction Date,Transaction Amount,Payment Status,UPI ID
15/01/2025,₹250.00,Completed,merchant@upi
15/01/2025,₹180.50,Completed,merchant@upi
16/01/2025,₹500.00,Completed,merchant@upi
16/01/2025,₹100.00,Pending,merchant@upi
"""
        result = parser.parse(io.StringIO(csv_text))

        assert len(result) == 2
        assert result.loc[result["date"] == pd.Timestamp("2025-01-15"), "txn_count"].values[0] == 2

    def test_paytm_format(self, parser):
        """Paytm-style export with tab delimiter."""
        csv_text = """Txn Date\tTxn Amount\tTxn Status\tOrder ID
2025-01-10\t350\tSUCCESS\tPAY123
2025-01-10\t125\tSUCCESS\tPAY124
2025-01-10\t200\tFAILED\tPAY125
2025-01-11\t450\tSUCCESSFUL\tPAY126
"""
        result = parser.parse(io.StringIO(csv_text))

        assert len(result) == 2
        assert result.loc[result["date"] == pd.Timestamp("2025-01-10"), "txn_count"].values[0] == 2
        assert abs(result.loc[result["date"] == pd.Timestamp("2025-01-10"), "revenue"].values[0] - 475.0) < 0.01

    def test_currency_symbol_handling(self, parser):
        """Amounts with ₹ signs and $ signs."""
        csv_text = """Date,Amount,Status
2025-01-01,"₹ 500",Success
2025-01-01,"₹250.00",Success
2025-01-02,$100.00,Success
"""
        result = parser.parse(io.StringIO(csv_text))
        assert not result.empty
        assert result["txn_count"].sum() >= 2  # At least some parsed

    def test_no_status_column(self, parser):
        """CSV without status column — assume all are successful."""
        csv_text = """Date,Amount,Description
2025-01-01,100,UPI Payment
2025-01-01,200,UPI Payment
2025-01-02,300,UPI Payment
"""
        result = parser.parse(io.StringIO(csv_text))
        assert len(result) == 2
        assert result["txn_count"].sum() == 3

    def test_date_format_dd_mm_yyyy(self, parser):
        """Indian date format DD/MM/YYYY."""
        csv_text = """Date,Amount,Status
01/01/2025,100,Success
02/01/2025,200,Success
03/01/2025,300,Success
"""
        result = parser.parse(io.StringIO(csv_text))
        assert len(result) == 3

    def test_fills_missing_dates(self, parser):
        """Missing dates should be filled with zero."""
        csv_text = """Date,Amount,Status
2025-01-01,100,Success
2025-01-03,200,Success
2025-01-05,300,Success
"""
        result = parser.parse(io.StringIO(csv_text))
        assert len(result) == 5  # Jan 1-5 inclusive
        # Jan 2 and Jan 4 should have 0 txns
        assert result.loc[result["date"] == pd.Timestamp("2025-01-02"), "txn_count"].values[0] == 0

    def test_empty_csv_raises(self, parser):
        """Empty CSV should raise ValueError."""
        with pytest.raises(ValueError, match="empty"):
            parser.parse(io.StringIO(""))

    def test_no_date_column_raises(self, parser):
        """CSV without recognizable date column should raise."""
        csv_text = """Name,Value,Category
Item1,100,Cat1
Item2,200,Cat2
"""
        with pytest.raises(ValueError, match="date column"):
            parser.parse(io.StringIO(csv_text))

    def test_semicolon_delimiter(self, parser):
        """Support semicolon-delimited CSV."""
        csv_text = """Date;Amount;Status
2025-01-01;100;Success
2025-01-02;200;Success
"""
        result = parser.parse(io.StringIO(csv_text))
        assert len(result) == 2

    def test_large_dataset(self, parser):
        """Verify handling of a larger dataset."""
        rows = ["Date,Amount,Status"]
        import random
        random.seed(42)
        for day in range(1, 91):
            d = f"2025-{(day - 1) // 30 + 1:02d}-{(day - 1) % 30 + 1:02d}"
            for _ in range(random.randint(20, 80)):
                amt = round(random.uniform(10, 500), 2)
                status = random.choice(["Success", "Success", "Success", "Failed"])
                rows.append(f"{d},{amt},{status}")

        result = parser.parse(io.StringIO("\n".join(rows)))
        assert len(result) >= 80  # Should have most of the 90 days
        assert result["txn_count"].sum() > 0
