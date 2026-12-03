"""Hypothesis property tests for day-count additivity and bounds (T-303)."""

from datetime import date

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st

from bondpx.conventions.daycount import year_fraction
from bondpx.models.enums import DayCount

_DATES = st.dates(min_value=date(1990, 1, 1), max_value=date(2060, 12, 31))


@pytest.mark.property
@pytest.mark.parametrize("dc", [DayCount.ACT_360, DayCount.ACT_365F, DayCount.ACT_ACT_ISDA])
@given(a=_DATES, b=_DATES, c=_DATES)
def test_act_additivity(dc: DayCount, a: date, b: date, c: date) -> None:
    d1, d2, d3 = sorted((a, b, c))
    assume(d1 <= d2 <= d3)
    yf_ac = year_fraction(d1, d3, dc)
    yf_ab_bc = year_fraction(d1, d2, dc) + year_fraction(d2, d3, dc)
    assert yf_ac == pytest.approx(yf_ab_bc, abs=1e-12)
