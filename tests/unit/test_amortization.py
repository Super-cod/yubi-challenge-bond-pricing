"""Amortisation dated mid-period (regression).

Amortisation is paid with the coupon at the end of the period that contains its date.
Settlement after the contractual date but before that period end used to deduct the
amount from the outstanding notional anyway. That doubled every remaining flow "per 100
of outstanding" and reported a 74% yield for a par-ish bond (sample bond B0000001).
"""

from __future__ import annotations

from datetime import date

import pytest

from bondpx.conventions.calendar import Calendar
from bondpx.engine.backend import PythonBatchBackend, RustBatchBackend
from bondpx.models.enums import BDC, DayCount, QuoteKind, ResultStatus
from bondpx.models.market import Quote
from bondpx.models.termsheet import TermSheet
from bondpx.pricing.accrued import compute_accrued
from bondpx.pricing.cashflows import build_cashflows
from bondpx.pricing.solver import solve_yield_from_dirty_price
from bondpx.schedule.generator import generate_schedule

CAL = Calendar()
SETTLE = date(2026, 12, 7)  # after the 2026-11-06 amortisation date, before 2027-02-19

TS = TermSheet.model_validate(
    {
        "bond_id": "AM1",
        "currency": "INR",
        "face_value": 100.0,
        "issue_date": date(2020, 2, 19),
        "maturity_date": date(2033, 8, 19),
        "coupon_rate": 0.0578,
        "frequency": 2,
        "day_count": DayCount.ACT_ACT_ICMA,
        "bdc": BDC.UNADJUSTED,
        "amortization": (
            {"date": date(2026, 11, 6), "amount": 50.0},
            {"date": date(2033, 8, 19), "amount": 50.0},
        ),
    }
)


def test_outstanding_notional_matches_remaining_principal_flows() -> None:
    periods = generate_schedule(TS, CAL)
    cfs = build_cashflows(TS, CAL, periods)
    acc = compute_accrued(TS, SETTLE, CAL, periods, cfs)
    remaining = sum(cf.principal_amount for cf in cfs if cf.pay_date > SETTLE)
    assert acc.outstanding_notional == pytest.approx(remaining)
    assert acc.outstanding_notional == 100.0  # the 50 is still unpaid until 2027-02-19


def test_bond_at_coupon_yield_is_near_par() -> None:
    periods = generate_schedule(TS, CAL)
    cfs = build_cashflows(TS, CAL, periods)
    acc = compute_accrued(TS, SETTLE, CAL, periods, cfs)
    clean = 99.709178
    ytm = solve_yield_from_dirty_price(TS, acc, periods, cfs, clean + acc.accrued_per_100)
    assert 0.0578 < ytm < 0.0600  # slightly below par -> slightly above the coupon


def test_both_backends_agree_on_mid_period_amortisation() -> None:
    pytest.importorskip("bondpx._core")
    quotes = {"AM1": Quote(bond_id="AM1", kind=QuoteKind.CLEAN_PRICE, value=99.709178)}
    cals = {"WEEKENDS_ONLY": CAL}
    (py,) = PythonBatchBackend().price_batch([TS], quotes, cals, SETTLE, SETTLE, {})
    (rs,) = RustBatchBackend().price_batch([TS], quotes, cals, SETTLE, SETTLE, {})
    assert py.status == rs.status == ResultStatus.OK
    assert rs.outstanding_notional == py.outstanding_notional == 100.0
    assert rs.ytm == pytest.approx(py.ytm, abs=1e-10)
    assert rs.dirty_price == pytest.approx(py.dirty_price, abs=1e-10)
