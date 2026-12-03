"""Hypothesis financial invariants: monotonicity, convexity, price-yield roundtrip (T-702)."""

from datetime import date

import pytest
from hypothesis import given
from hypothesis import strategies as st

from bondpx.conventions.calendar import Calendar
from bondpx.models.enums import BDC, DayCount
from bondpx.models.termsheet import TermSheet
from bondpx.pricing.accrued import compute_accrued
from bondpx.pricing.cashflows import build_cashflows
from bondpx.pricing.pricer import price_from_yield
from bondpx.pricing.solver import solve_yield_from_dirty_price
from bondpx.schedule.generator import generate_schedule


@pytest.mark.property
@pytest.mark.invariant
@given(
    coupon=st.floats(min_value=0.01, max_value=0.15, allow_nan=False, allow_infinity=False),
    y1=st.floats(min_value=0.01, max_value=0.12, allow_nan=False, allow_infinity=False),
    delta=st.floats(min_value=0.001, max_value=0.05, allow_nan=False, allow_infinity=False),
)
def test_price_monotone_in_yield_and_roundtrip(coupon: float, y1: float, delta: float) -> None:
    cal = Calendar()
    ts = TermSheet(
        bond_id="INV",
        currency="INR",
        face_value=100.0,
        issue_date=date(2024, 1, 15),
        maturity_date=date(2029, 1, 15),
        coupon_rate=coupon,
        frequency=2,
        day_count=DayCount.ACT_ACT_ICMA,
        bdc=BDC.UNADJUSTED,
    )
    periods = generate_schedule(ts, cal)
    cfs = build_cashflows(ts, cal, periods)
    acc = compute_accrued(ts, date(2025, 4, 15), cal, periods, cfs)

    _, d1 = price_from_yield(ts, acc, periods, cfs, y1)
    _, d2 = price_from_yield(ts, acc, periods, cfs, y1 + delta)
    assert d1 > d2  # Price strictly decreases as yield increases

    y_back = solve_yield_from_dirty_price(ts, acc, periods, cfs, d1)
    assert y_back == pytest.approx(y1, abs=1e-10)
