"""Yield-to-call and yield-to-worst for callable bonds (T-311).

For each call date after settlement the bond is treated as redeemed on that date: the
schedule is truncated at the call date, the coupon of the period containing the call date
is accrued only up to the call date, and the outstanding notional is repaid at
`call_price / 100`. The yield of that truncated bond at the market dirty price is the
yield-to-call; YTW is the minimum over all calls and maturity (ties -> earliest date).

This is a deterministic worst-case yield measure, not an option-adjusted valuation
(no rate model), which is the documented scope (PROJECT_ANALYSIS A1).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from bondpx.conventions.daycount import year_fraction
from bondpx.models.results import Cashflow, Period
from bondpx.models.termsheet import TermSheet
from bondpx.pricing.accrued import AccruedInfo
from bondpx.pricing.solver import solve_yield_detailed


@dataclass(frozen=True, slots=True)
class YieldToWorst:
    ytw: float
    ytw_date: date
    yield_to_calls: tuple[tuple[date, float], ...]


def _truncate_at_call(
    ts: TermSheet,
    periods: list[Period],
    cashflows: list[Cashflow],
    call_date: date,
    call_price: float,
) -> tuple[list[Period], list[Cashflow]]:
    """Schedule and cash flows of the bond if it is called (redeemed) on `call_date`."""
    out_p: list[Period] = []
    out_c: list[Cashflow] = []
    for p, cf in zip(periods, cashflows, strict=True):
        if p.acc_start >= call_date:
            break
        if p.acc_end < call_date:
            out_p.append(p)
            out_c.append(cf)
            continue
        # Period containing (or ending on) the call date: accrue to the call date and redeem.
        yf = (
            year_fraction(
                p.acc_start,
                call_date,
                ts.day_count,
                ref_start=p.ref_start,
                ref_end=p.ref_end,
                freq=ts.frequency,
                is_maturity=False,
            )
            if ts.frequency > 0
            else 0.0
        )
        coupon = cf.notional_outstanding * cf.coupon_rate * yf
        # Amortisation due by the call date is repaid at par; the rest of the notional this
        # period accrues on is redeemed at the call price.
        scheduled_amort = sum(
            a.amount for a in ts.amortization if p.acc_start < a.pay_date <= call_date
        )
        remaining = max(0.0, cf.notional_outstanding - scheduled_amort)
        principal = scheduled_amort + remaining * call_price / 100.0
        out_p.append(p.model_copy(update={"acc_end": call_date, "pay_date": call_date}))
        out_c.append(
            cf.model_copy(
                update={
                    "acc_end": call_date,
                    "pay_date": call_date,
                    "year_fraction": yf,
                    "coupon_amount": coupon,
                    "principal_amount": principal,
                    "total_amount": coupon + principal,
                }
            )
        )
        break
    return out_p, out_c


def yield_to_worst(
    ts: TermSheet,
    accrued: AccruedInfo,
    periods: list[Period],
    cashflows: list[Cashflow],
    dirty_price: float,
    ytm: float,
) -> YieldToWorst:
    """Compute YTW over all future call dates and maturity."""
    settle = accrued.settlement_date
    ytcs: list[tuple[date, float]] = []
    for call in ts.calls:
        if call.call_date <= settle:
            continue
        p_tr, c_tr = _truncate_at_call(ts, periods, cashflows, call.call_date, call.price)
        # The truncated bond is shorter than the original, so `current_period_idx` stays valid.
        y = solve_yield_detailed(ts, accrued, p_tr, c_tr, dirty_price, wide=True).ytm
        ytcs.append((call.call_date, y))

    # Minimum yield; exact ties resolve to the earliest redemption date (deterministic).
    best_y, best_date = min((y, d) for d, y in (*ytcs, (ts.maturity_date, ytm)))
    return YieldToWorst(ytw=best_y, ytw_date=best_date, yield_to_calls=tuple(ytcs))
