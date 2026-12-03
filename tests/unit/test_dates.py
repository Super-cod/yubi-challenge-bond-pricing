"""Unit and Hypothesis property tests for date serial utilities (T-204)."""

from datetime import date

from hypothesis import given
from hypothesis import strategies as st

from bondpx.conventions.dates import (
    add_months,
    days_in_month,
    from_serial,
    is_leap,
    is_month_end,
    to_serial,
)


def test_serial_epoch() -> None:
    assert to_serial(date(1970, 1, 1)) == 0
    assert from_serial(0) == date(1970, 1, 1)


def test_add_months_examples() -> None:
    assert add_months(date(2024, 1, 31), 1) == date(2024, 2, 29)
    assert add_months(date(2023, 2, 28), 1, eom=True) == date(2023, 3, 31)
    assert add_months(date(2023, 2, 28), 1, eom=False) == date(2023, 3, 28)
    assert add_months(date(2024, 3, 31), -1) == date(2024, 2, 29)


def test_leap_and_month_end() -> None:
    assert is_leap(2024) is True
    assert is_leap(1900) is False
    assert is_leap(2000) is True
    assert days_in_month(2024, 2) == 29
    assert days_in_month(2023, 2) == 28
    assert is_month_end(date(2024, 2, 29)) is True
    assert is_month_end(date(2024, 2, 28)) is False


@given(st.dates(min_value=date(1900, 1, 1), max_value=date(2200, 12, 31)))
def test_serial_roundtrip_hypothesis(d: date) -> None:
    assert from_serial(to_serial(d)) == d
