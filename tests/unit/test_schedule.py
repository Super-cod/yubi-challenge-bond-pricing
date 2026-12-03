"""Unit tests for coupon schedule generation (T-304)."""

from datetime import date

from bondpx.conventions.calendar import Calendar
from bondpx.models.enums import BDC, DayCount, StubType
from bondpx.models.termsheet import TermSheet
from bondpx.schedule.generator import generate_schedule


def test_regular_semiannual_and_zero_coupon() -> None:
    cal = Calendar()
    ts = TermSheet(
        bond_id="REG2Y",
        currency="INR",
        face_value=100.0,
        issue_date=date(2024, 1, 15),
        maturity_date=date(2026, 1, 15),
        coupon_rate=0.07,
        frequency=2,
        day_count=DayCount.ACT_ACT_ICMA,
        bdc=BDC.UNADJUSTED,
    )
    periods = generate_schedule(ts, cal)
    assert len(periods) == 4
    assert all(not p.is_stub for p in periods)
    assert periods[0].acc_start == date(2024, 1, 15)
    assert periods[-1].acc_end == date(2026, 1, 15)

    zcb = TermSheet(
        bond_id="ZCB",
        currency="INR",
        face_value=100.0,
        issue_date=date(2024, 1, 15),
        maturity_date=date(2026, 1, 15),
        coupon_rate=0.0,
        frequency=0,
        day_count=DayCount.ACT_365F,
    )
    z_periods = generate_schedule(zcb, cal)
    assert len(z_periods) == 1
    assert z_periods[0].acc_start == date(2024, 1, 15)


def test_short_and_long_first_stubs_and_eom() -> None:
    cal = Calendar()
    short_ts = TermSheet(
        bond_id="SF",
        currency="INR",
        face_value=100.0,
        issue_date=date(2024, 3, 1),
        maturity_date=date(2025, 1, 31),
        coupon_rate=0.08,
        frequency=2,
        day_count=DayCount.ACT_ACT_ICMA,
        eom=True,
        stub=StubType.SHORT_FIRST,
    )
    sf = generate_schedule(short_ts, cal)
    assert len(sf) == 2
    assert sf[0].is_stub is True
    assert sf[0].acc_end == date(2024, 7, 31)

    long_ts = short_ts.model_copy(update={"stub": StubType.LONG_FIRST})
    lf = generate_schedule(long_ts, cal)
    assert len(lf) == 1
    assert lf[0].is_stub is True
    assert lf[0].acc_start == date(2024, 3, 1)
    assert lf[0].acc_end == date(2025, 1, 31)
