"""Cash-flow schedule builder with step-ups and amortization (T-305)."""

from __future__ import annotations

from datetime import date

from bondpx.conventions.calendar import Calendar
from bondpx.conventions.daycount import year_fraction
from bondpx.models.results import Cashflow, Period
from bondpx.models.termsheet import TermSheet
from bondpx.schedule.generator import generate_schedule


def _coupon_rate_at(ts: TermSheet, acc_start: date) -> float:
    if ts.frequency == 0:
        return 0.0
    rate = ts.coupon_rate
    for step in ts.coupon_steps:
        if step.from_date <= acc_start:
            rate = step.rate
        else:
            break
    return rate


def outstanding_notional_at(ts: TermSheet, as_of: date) -> float:
    """Return remaining principal notional as of `as_of` (amortizations <= as_of deducted)."""
    amortized = sum(a.amount for a in ts.amortization if a.pay_date <= as_of)
    return max(0.0, ts.face_value - amortized)


def build_cashflows(
    ts: TermSheet,
    cal: Calendar,
    periods: list[Period] | None = None,
) -> list[Cashflow]:
    """Build deterministic cashflows from `ts` and its coupon schedule."""
    if periods is None:
        periods = generate_schedule(ts, cal)

    out: list[Cashflow] = []
    n = len(periods)
    for idx, p in enumerate(periods):
        is_last = idx == n - 1
        notional = outstanding_notional_at(ts, p.acc_start)
        cpn_rate = _coupon_rate_at(ts, p.acc_start)
        if ts.frequency == 0:
            yf = 0.0
            cpn_amt = 0.0
        else:
            yf = year_fraction(
                p.acc_start,
                p.acc_end,
                ts.day_count,
                ref_start=p.ref_start,
                ref_end=p.ref_end,
                freq=ts.frequency,
                is_maturity=is_last,
            )
            cpn_amt = notional * cpn_rate * yf

        if ts.amortization:
            prin_amt = sum(
                a.amount for a in ts.amortization if p.acc_start < a.pay_date <= p.acc_end
            )
        else:
            prin_amt = ts.face_value if is_last else 0.0

        out.append(
            Cashflow(
                bond_id=ts.bond_id,
                period_no=idx + 1,
                acc_start=p.acc_start,
                acc_end=p.acc_end,
                pay_date=p.pay_date,
                year_fraction=yf,
                coupon_rate=cpn_rate,
                notional_outstanding=notional,
                coupon_amount=cpn_amt,
                principal_amount=prin_amt,
                total_amount=cpn_amt + prin_amt,
                is_stub=p.is_stub,
            )
        )
    return out
