"""Golden bond pricing tests against QuantLib oracle (T-701)."""

from datetime import date

import pytest
import QuantLib as ql

from bondpx.conventions.calendar import Calendar
from bondpx.models.enums import BDC, DayCount
from bondpx.models.termsheet import TermSheet
from bondpx.pricing.accrued import compute_accrued
from bondpx.pricing.cashflows import build_cashflows
from bondpx.pricing.pricer import price_from_yield
from bondpx.schedule.generator import generate_schedule


@pytest.mark.golden
def test_fixed_rate_bond_matches_quantlib() -> None:
    issue = date(2024, 1, 15)
    maturity = date(2029, 1, 15)
    settle = date(2025, 4, 15)
    coupon = 0.075
    ytm = 0.081

    # bondpx
    cal = Calendar()
    ts = TermSheet(
        bond_id="QL1",
        currency="USD",
        face_value=100.0,
        issue_date=issue,
        maturity_date=maturity,
        coupon_rate=coupon,
        frequency=2,
        day_count=DayCount.THIRTY_360_US,
        bdc=BDC.UNADJUSTED,
    )
    periods = generate_schedule(ts, cal)
    cfs = build_cashflows(ts, cal, periods)
    acc = compute_accrued(ts, settle, cal, periods, cfs)
    clean_px, dirty_px = price_from_yield(ts, acc, periods, cfs, ytm)

    # QuantLib
    ql_settle = ql.Date(settle.day, settle.month, settle.year)
    ql.Settings.instance().evaluationDate = ql_settle
    sched = ql.Schedule(
        ql.Date(issue.day, issue.month, issue.year),
        ql.Date(maturity.day, maturity.month, maturity.year),
        ql.Period(ql.Semiannual),
        ql.NullCalendar(),
        ql.Unadjusted,
        ql.Unadjusted,
        ql.DateGeneration.Backward,
        False,
    )
    ql_dc = ql.Thirty360(ql.Thirty360.BondBasis)
    bond = ql.FixedRateBond(0, 100.0, sched, [coupon], ql_dc)
    ql_clean = bond.cleanPrice(ytm, ql_dc, ql.Compounded, ql.Semiannual, ql_settle)
    ql_dirty = bond.dirtyPrice(ytm, ql_dc, ql.Compounded, ql.Semiannual, ql_settle)

    assert clean_px == pytest.approx(ql_clean, abs=1e-9)
    assert dirty_px == pytest.approx(ql_dirty, abs=1e-9)
