"""Unit tests for deterministic CSV/JSON writers and CSV injection guard (T-206)."""

import hashlib
from datetime import date
from pathlib import Path

from bondpx.io.writers import format_float, sanitize_csv_cell, write_results_csv
from bondpx.models.enums import ResultStatus
from bondpx.models.results import PricingResult


def test_format_float_neg_zero_and_nan() -> None:
    assert format_float(-0.0) == "0.0000000000"
    assert format_float(-1e-15) == "0.0000000000"
    assert format_float(float("nan")) == ""
    assert format_float(101.25) == "101.2500000000"


def test_csv_injection_neutralized() -> None:
    assert sanitize_csv_cell("=CMD()") == "'=CMD()"
    assert sanitize_csv_cell("+1+1") == "'+1+1"
    assert sanitize_csv_cell("-2+3") == "'-2+3"
    assert sanitize_csv_cell("@SUM(A1)") == "'@SUM(A1)"
    assert sanitize_csv_cell("B001") == "B001"


def test_write_results_csv_deterministic_sha256(tmp_path: Path) -> None:
    rows = [
        PricingResult(
            bond_id="B001",
            status=ResultStatus.OK,
            warnings=("W_BACKEND_FALLBACK", "W_CALENDAR_HORIZON"),
            settlement_date=date(2026, 12, 4),
            outstanding_notional=100.0,
            clean_price=101.5,
            dirty_price=102.0,
            accrued_interest=0.5,
            ytm=0.07,
        )
    ]
    p1 = tmp_path / "r1.csv"
    p2 = tmp_path / "r2.csv"
    write_results_csv(p1, rows)
    write_results_csv(p2, rows)
    h1 = hashlib.sha256(p1.read_bytes()).hexdigest()
    h2 = hashlib.sha256(p2.read_bytes()).hexdigest()
    assert h1 == h2
    assert b"\r\n" not in p1.read_bytes()
