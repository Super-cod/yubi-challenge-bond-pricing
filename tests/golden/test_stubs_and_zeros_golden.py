"""Golden tests for stub periods, YF_COMPOUND and zero-coupon bonds.

Stub and YF_COMPOUND cases are checked against QuantLib. Zero-coupon ACT/ACT ICMA is
checked against a hand-computed year fraction, because QuantLib's ISMA basis without a
coupon schedule rounds to whole months.

Regression context: STREET exponents used to count a stub as a whole period. That mispriced
an in-stub short-first bond by -0.64 and short-last bonds by -1.30 and -1.40 price points.
ICMA zeros used to measure their whole life as one year.
"""

from __future__ import annotations

from datetime import date

import pytest
import QuantLib as ql

from bondpx.conventions.calendar import Calendar
from bondpx.models.enums import BDC, DayCount, StubType, YieldConvention
from bondpx.models.termsheet import TermSheet
from bondpx.pricing.accrued import compute_accrued
from bondpx.pricing.cashflows import build_cashflows
from bondpx.pricing.pricer import price_from_yield
from bondpx.schedule.generator import generate_schedule


def _qd(d: date) -> ql.Date:
    return ql.Date(d.day, d.month, d.year)


def _bondpx_price(ts: TermSheet, settle: date, y: float) -> tuple[float, float]:
    cal = Calendar()
    periods = generate_schedule(ts, cal)
    cfs = build_cashflows(ts, cal, periods)
    acc = compute_accrued(ts, settle, cal, periods, cfs)
    return price_from_yield(ts, acc, periods, cfs, y)


@pytest.mark.golden
@pytest.mark.parametrize(
    ("issue", "maturity", "settle", "stub"),
    [
        (date(2024, 1, 15), date(2029, 1, 15), date(2025, 4, 15), StubType.SHORT_FIRST),  # regular
        (date(2024, 3, 1), date(2029, 1, 15), date(2024, 4, 1), StubType.SHORT_FIRST),  # in stub
        (date(2024, 3, 1), date(2029, 1, 15), date(2025, 4, 1), StubType.SHORT_FIRST),  # after
        (date(2024, 1, 15), date(2028, 10, 15), date(2028, 8, 1), StubType.SHORT_LAST),  # in stub
        (date(2024, 1, 15), date(2028, 10, 15), date(2026, 8, 1), StubType.SHORT_LAST),  # before
    ],
)
def test_icma_stub_bonds_match_quantlib(
    issue: date, maturity: date, settle: date, stub: StubType
) -> None:
    coupon, y = 0.07, 0.065
    ts = TermSheet(
        bond_id="STUB",
        currency="USD",
        face_value=100.0,
        issue_date=issue,
        maturity_date=maturity,
        coupon_rate=coupon,
        frequency=2,
        day_count=DayCount.ACT_ACT_ICMA,
        bdc=BDC.UNADJUSTED,
        stub=stub,
    )
    clean, dirty = _bondpx_price(ts, settle, y)

    ql.Settings.instance().evaluationDate = _qd(settle)
    rule = (
        ql.DateGeneration.Backward
        if stub in (StubType.SHORT_FIRST, StubType.LONG_FIRST)
        else ql.DateGeneration.Forward
    )
    sched = ql.Schedule(
        _qd(issue),
        _qd(maturity),
        ql.Period(ql.Semiannual),
        ql.NullCalendar(),
        ql.Unadjusted,
        ql.Unadjusted,
        rule,
        False,
    )
    dc = ql.ActualActual(ql.ActualActual.ISMA, sched)
    bond = ql.FixedRateBond(0, 100.0, sched, [coupon], dc)
    assert clean == pytest.approx(
        bond.cleanPrice(y, dc, ql.Compounded, ql.Semiannual, _qd(settle)), abs=1e-9
    )
    assert dirty == pytest.approx(
        bond.dirtyPrice(y, dc, ql.Compounded, ql.Semiannual, _qd(settle)), abs=1e-9
    )


@pytest.mark.golden
def test_yf_compound_act365f_matches_quantlib() -> None:
    issue, maturity, settle = date(2024, 2, 10), date(2031, 2, 10), date(2026, 5, 20)
    coupon, y = 0.0725, 0.0812
    ts = TermSheet(
        bond_id="YFC",
        currency="INR",
        face_value=100.0,
        issue_date=issue,
        maturity_date=maturity,
        coupon_rate=coupon,
        frequency=2,
        day_count=DayCount.ACT_365F,
        bdc=BDC.UNADJUSTED,
        yield_convention=YieldConvention.YF_COMPOUND,
    )
    clean, dirty = _bondpx_price(ts, settle, y)

    ql.Settings.instance().evaluationDate = _qd(settle)
    sched = ql.Schedule(
        _qd(issue),
        _qd(maturity),
        ql.Period(ql.Semiannual),
        ql.NullCalendar(),
        ql.Unadjusted,
        ql.Unadjusted,
        ql.DateGeneration.Backward,
        False,
    )
    dc = ql.Actual365Fixed()
    bond = ql.FixedRateBond(0, 100.0, sched, [coupon], dc)
    assert dirty == pytest.approx(
        bond.dirtyPrice(y, dc, ql.Compounded, ql.Semiannual, _qd(settle)), abs=1e-9
    )
    assert clean == pytest.approx(
        bond.cleanPrice(y, dc, ql.Compounded, ql.Semiannual, _qd(settle)), abs=1e-9
    )


@pytest.mark.golden
def test_zero_coupon_act365f_matches_quantlib() -> None:
    issue, maturity, settle, y = date(2020, 3, 2), date(2041, 9, 16), date(2026, 12, 7), 0.0731
    ts = TermSheet(
        bond_id="Z365",
        currency="INR",
        face_value=100.0,
        issue_date=issue,
        maturity_date=maturity,
        coupon_rate=0.0,
        frequency=0,
        day_count=DayCount.ACT_365F,
        bdc=BDC.UNADJUSTED,
    )
    _, dirty = _bondpx_price(ts, settle, y)

    ql.Settings.instance().evaluationDate = _qd(settle)
    bond = ql.ZeroCouponBond(
        0, ql.NullCalendar(), 100.0, _qd(maturity), ql.Unadjusted, 100.0, _qd(issue)
    )
    expected = bond.dirtyPrice(y, ql.Actual365Fixed(), ql.Compounded, ql.Annual, _qd(settle))
    assert dirty == pytest.approx(expected, abs=1e-9)


@pytest.mark.golden
def test_zero_coupon_icma_uses_annual_notional_periods() -> None:
    # Settle 2026-12-07, maturity 2043-03-19: 16 whole years back to 2027-03-19, plus the
    # partial notional year 2026-03-19..2027-03-19 (365 days) covering 102 days.
    issue, maturity, settle, y = date(2016, 9, 8), date(2043, 3, 19), date(2026, 12, 7), 0.0776
    ts = TermSheet(
        bond_id="ZICMA",
        currency="INR",
        face_value=100.0,
        issue_date=issue,
        maturity_date=maturity,
        coupon_rate=0.0,
        frequency=0,
        day_count=DayCount.ACT_ACT_ICMA,
        bdc=BDC.UNADJUSTED,
    )
    _, dirty = _bondpx_price(ts, settle, y)
    t = 16.0 + (date(2027, 3, 19) - settle).days / (date(2027, 3, 19) - date(2026, 3, 19)).days
    assert dirty == pytest.approx(100.0 * (1.0 + y) ** -t, abs=1e-9)


@pytest.mark.golden
def test_thirty_360_remaining_fraction_is_period_minus_accrued() -> None:
    # Coupon dates on the 31st: under 30/360 Bond Basis, Jul-31 -> Dec-07 is 127 days but
    # Dec-07 -> Jan-31 is 54, not 180 - 127 = 53. The remaining fraction must be E - A
    # (SIFMA); measuring [settle, next coupon] directly used to misprice by 0.028.
    issue, maturity, settle, coupon, y = (
        date(2020, 12, 9), date(2037, 1, 31), date(2026, 12, 7), 0.099771, 0.0998
    )  # fmt: skip
    ts = TermSheet(
        bond_id="T31",
        currency="USD",
        face_value=100.0,
        issue_date=issue,
        maturity_date=maturity,
        coupon_rate=coupon,
        frequency=2,
        day_count=DayCount.THIRTY_360_US,
        bdc=BDC.UNADJUSTED,
        stub=StubType.SHORT_FIRST,
    )
    clean, _ = _bondpx_price(ts, settle, y)

    ql.Settings.instance().evaluationDate = _qd(settle)
    sched = ql.Schedule(
        _qd(issue),
        _qd(maturity),
        ql.Period(ql.Semiannual),
        ql.NullCalendar(),
        ql.Unadjusted,
        ql.Unadjusted,
        ql.DateGeneration.Backward,
        False,
    )
    dc = ql.Thirty360(ql.Thirty360.BondBasis)
    bond = ql.FixedRateBond(0, 100.0, sched, [coupon], dc)
    assert clean == pytest.approx(
        bond.cleanPrice(y, dc, ql.Compounded, ql.Semiannual, _qd(settle)), abs=1e-9
    )


@pytest.mark.golden
def test_thirty_360_period_across_february_uses_fixed_180_day_period() -> None:
    # Aug-30 -> Feb-28 is 178 days in 30/360. Street (SIFMA) convention still treats each
    # coupon period as one period of E = 360/f = 180 days: first exponent (E - A) / E, then
    # +1 per period. Hand-computed: A = Aug-30 -> Dec-07 = 97 days.
    ts = TermSheet(
        bond_id="TFEB",
        currency="USD",
        face_value=100.0,
        issue_date=date(2021, 8, 30),
        maturity_date=date(2027, 8, 30),
        coupon_rate=0.08,
        frequency=2,
        day_count=DayCount.THIRTY_360_US,
        bdc=BDC.UNADJUSTED,
    )
    settle, y = date(2026, 12, 7), 0.075
    clean, dirty = _bondpx_price(ts, settle, y)
    e0 = (180 - 97) / 180
    flows = [(100 * 0.08 * 178 / 360, e0), (100 * 0.08 * 182 / 360 + 100.0, e0 + 1.0)]
    expected_dirty = sum(a * (1 + y / 2) ** -e for a, e in flows)
    assert dirty == pytest.approx(expected_dirty, abs=1e-9)
    assert clean == pytest.approx(expected_dirty - 100 * 0.08 * 97 / 360, abs=1e-9)
