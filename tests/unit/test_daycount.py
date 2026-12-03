"""Unit tests for all 8 day-count conventions (T-303)."""

from datetime import date

import pytest

from bondpx.conventions.daycount import day_count, year_fraction
from bondpx.errors import ConventionError
from bondpx.models.enums import DayCount


def test_zero_interval_and_ordering() -> None:
    d = date(2025, 6, 15)
    for dc in DayCount:
        if dc == DayCount.ACT_ACT_ICMA:
            assert (
                year_fraction(
                    d, d, dc, ref_start=date(2025, 1, 1), ref_end=date(2025, 7, 1), freq=2
                )
                == 0.0
            )
        else:
            assert year_fraction(d, d, dc) == 0.0
        assert day_count(d, d, dc) == 0

    with pytest.raises(ConventionError):
        year_fraction(date(2025, 6, 2), date(2025, 6, 1), DayCount.ACT_365F)


def test_thirty_360_variants() -> None:
    d1, d2 = date(2024, 1, 31), date(2024, 3, 31)
    assert day_count(d1, d2, DayCount.THIRTY_360_US) == 60
    assert day_count(d1, d2, DayCount.THIRTY_E_360) == 60

    # 30E/360 ISDA Feb-29 maturity rule
    f1, f2 = date(2024, 1, 15), date(2024, 2, 29)
    assert day_count(f1, f2, DayCount.THIRTY_E_360_ISDA, is_maturity=False) == 45
    assert day_count(f1, f2, DayCount.THIRTY_E_360_ISDA, is_maturity=True) == 44


def test_act_act_isda_multi_year() -> None:
    # 2024 is leap (366), 2025 is non-leap (365)
    yf = year_fraction(date(2024, 7, 1), date(2025, 7, 1), DayCount.ACT_ACT_ISDA)
    expected = 184 / 366.0 + 181 / 365.0
    assert yf == pytest.approx(expected, abs=1e-12)


def test_act_act_icma_and_in() -> None:
    yf = year_fraction(
        date(2025, 1, 15),
        date(2025, 7, 15),
        DayCount.ACT_ACT_ICMA,
        ref_start=date(2025, 1, 15),
        ref_end=date(2025, 7, 15),
        freq=2,
    )
    assert yf == pytest.approx(0.5, abs=1e-12)

    with pytest.raises(ConventionError):
        year_fraction(date(2025, 1, 15), date(2025, 7, 15), DayCount.ACT_ACT_ICMA)

    # ACT_365_IN: 2024-01-01 to 2024-07-01 spans Feb 29 -> 366 denominator
    yf_in = year_fraction(date(2024, 1, 1), date(2024, 7, 1), DayCount.ACT_365_IN)
    assert yf_in == pytest.approx(182 / 366.0, abs=1e-12)
