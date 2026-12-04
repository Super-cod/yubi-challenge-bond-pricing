"""Settlement date derivation and accrued interest calculation (T-306)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from bondpx.conventions.bdc import adjust
from bondpx.conventions.calendar import Calendar
from bondpx.conventions.dates import from_serial, to_serial
from bondpx.conventions.daycount import year_fraction
from bondpx.errors import SettledAfterMaturityError, ValidationError
from bondpx.models.enums import BDC
from bondpx.models.results import Cashflow, Period
from bondpx.models.termsheet import TermSheet


@dataclass(frozen=True, slots=True)
class AccruedInfo:
    settlement_date: date
    outstanding_notional: float
    accrued_per_100: float
    is_ex_coupon: bool
    current_period_idx: int | None
    prev_coupon_date: date | None
    next_coupon_date: date | None


def derive_settlement_date(as_of: date, settlement_lag: int, cal: Calendar) -> date:
    """Roll `as_of` forward to a business day and add `settlement_lag` business days."""
    base = adjust(to_serial(as_of), BDC.FOLLOWING, cal)
    return from_serial(cal.add_business_days(base, settlement_lag))


def compute_accrued(
    ts: TermSheet,
    settlement_date: date,
    cal: Calendar,
    periods: list[Period],
    cashflows: list[Cashflow],
) -> AccruedInfo:
    """Compute accrued interest per 100 of outstanding notional at `settlement_date`."""
    if settlement_date >= ts.maturity_date:
        raise SettledAfterMaturityError(
            f"Settlement date {settlement_date} is on or after maturity {ts.maturity_date}",
            context={"bond_id": ts.bond_id},
        )

    if settlement_date < ts.issue_date:
        # When-issued settlement is out of scope (PROJECT_ANALYSIS A7): pricing it as if
        # settled on the issue date would silently ignore the pre-issue discounting period.
        raise ValidationError(
            f"Settlement date {settlement_date} is before issue date {ts.issue_date} "
            "(pre-issue settlement unsupported)",
            context={"bond_id": ts.bond_id},
        )

    cur_idx: int | None = None
    for idx, p in enumerate(periods):
        if p.acc_start <= settlement_date < p.acc_end:
            cur_idx = idx
            break
    if cur_idx is None:
        # Handle case where settlement_date >= last acc_end but < maturity_date
        cur_idx = len(periods) - 1

    p = periods[cur_idx]
    cf = cashflows[cur_idx]
    # Outstanding notional = the notional the current period accrues on. Amortisation is paid
    # with the coupon at period end (see build_cashflows), so principal is still outstanding
    # until then even if its contractual date has passed. This keeps "per 100 of outstanding"
    # consistent with the remaining principal flows, which sum to exactly this notional.
    out_notional = cf.notional_outstanding
    if out_notional <= 0.0:
        raise SettledAfterMaturityError(
            f"Outstanding notional is 0 at settlement {settlement_date}",
            context={"bond_id": ts.bond_id},
        )
    prev_cpn = p.acc_start if cur_idx > 0 else None
    next_cpn = p.pay_date

    if ts.frequency == 0:
        return AccruedInfo(
            settlement_date=settlement_date,
            outstanding_notional=out_notional,
            accrued_per_100=0.0,
            is_ex_coupon=False,
            current_period_idx=cur_idx,
            prev_coupon_date=prev_cpn,
            next_coupon_date=next_cpn,
        )

    ex_coupon = False
    if ts.record_days > 0:
        ex_date = from_serial(cal.add_business_days(to_serial(p.pay_date), -ts.record_days))
        if settlement_date >= ex_date:
            ex_coupon = True

    if ex_coupon:
        yf_rem = year_fraction(
            settlement_date,
            p.acc_end,
            ts.day_count,
            ref_start=p.ref_start,
            ref_end=p.ref_end,
            freq=ts.frequency,
            is_maturity=(cur_idx == len(periods) - 1),
        )
        accrued_amt = -out_notional * cf.coupon_rate * yf_rem
    else:
        yf_acc = year_fraction(
            p.acc_start,
            settlement_date,
            ts.day_count,
            ref_start=p.ref_start,
            ref_end=p.ref_end,
            freq=ts.frequency,
            is_maturity=False,
        )
        accrued_amt = out_notional * cf.coupon_rate * yf_acc

    accrued_per_100 = accrued_amt * (100.0 / out_notional)
    return AccruedInfo(
        settlement_date=settlement_date,
        outstanding_notional=out_notional,
        accrued_per_100=accrued_per_100,
        is_ex_coupon=ex_coupon,
        current_period_idx=cur_idx,
        prev_coupon_date=prev_cpn,
        next_coupon_date=next_cpn,
    )
