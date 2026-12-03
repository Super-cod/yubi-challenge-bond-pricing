"""Unit tests for cashflows, accrued, pricing, solver, risk, and elasticity."""

from datetime import date

import pytest

from bondpx.analytics.elasticity import estimate_demand_elasticity
from bondpx.conventions.calendar import Calendar
from bondpx.io.loaders import TradeRecord
from bondpx.models.enums import BDC, DayCount
from bondpx.models.termsheet import TermSheet
from bondpx.pricing.accrued import compute_accrued
from bondpx.pricing.cashflows import build_cashflows
from bondpx.pricing.pricer import price_and_derivatives, price_from_yield
from bondpx.pricing.risk import compute_risk_metrics
from bondpx.pricing.solver import solve_yield_from_dirty_price
from bondpx.schedule.generator import generate_schedule


def _sample_bond() -> TermSheet:
    return TermSheet(
        bond_id="PAR10",
        currency="INR",
        face_value=100.0,
        issue_date=date(2024, 1, 15),
        maturity_date=date(2029, 1, 15),
        coupon_rate=0.08,
        frequency=2,
        day_count=DayCount.ACT_ACT_ICMA,
        bdc=BDC.UNADJUSTED,
    )


def test_par_bond_price_equals_100_on_coupon_date() -> None:
    cal = Calendar()
    ts = _sample_bond()
    periods = generate_schedule(ts, cal)
    cfs = build_cashflows(ts, cal, periods)
    acc = compute_accrued(ts, date(2025, 1, 15), cal, periods, cfs)
    assert acc.accrued_per_100 == pytest.approx(0.0, abs=1e-12)
    clean, dirty = price_from_yield(ts, acc, periods, cfs, 0.08)
    assert clean == pytest.approx(100.0, abs=1e-10)
    assert dirty == pytest.approx(100.0, abs=1e-10)


def test_solver_roundtrip_and_risk() -> None:
    cal = Calendar()
    ts = _sample_bond()
    periods = generate_schedule(ts, cal)
    cfs = build_cashflows(ts, cal, periods)
    acc = compute_accrued(ts, date(2025, 4, 1), cal, periods, cfs)

    y_true = 0.0925
    _, dirty = price_from_yield(ts, acc, periods, cfs, y_true)
    y_solved = solve_yield_from_dirty_price(ts, acc, periods, cfs, dirty)
    assert y_solved == pytest.approx(y_true, abs=1e-11)

    res = price_and_derivatives(ts, acc, periods, cfs, y_true)
    risk = compute_risk_metrics(ts, acc, periods, cfs, y_true)
    assert risk.modified_duration == pytest.approx(-res.dp_dy / res.dirty_price, abs=1e-12)
    assert risk.convexity > 0.0
    assert risk.dv01 > 0.0
    assert risk.yield_elasticity < 0.0


def test_empirical_elasticity_recovers_slope() -> None:
    trades = []
    for i in range(60):
        px = 90.0 + (i % 20)
        qty = 1e5 * (px**-2.5)
        trades.append(
            TradeRecord(
                trade_id=f"T{i}",
                bond_id="B1",
                trade_date=date(2026, 12, 4),
                clean_price=px,
                quantity=qty,
                side="BUY",
                rating_bucket="AAA",
                tenor_bucket="MID",
            )
        )
    out = estimate_demand_elasticity(trades)
    assert out[0]["bucket"] == "ALL"
    assert out[0]["sufficient"] is True
    assert out[0]["epsilon"] == pytest.approx(-2.5, abs=1e-6)
