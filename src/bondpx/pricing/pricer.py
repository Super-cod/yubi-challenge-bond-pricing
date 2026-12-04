"""Bond price and analytic yield derivatives from yield (T-307, T-308)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from bondpx.conventions.dates import add_months
from bondpx.conventions.daycount import year_fraction
from bondpx.errors import ValidationError
from bondpx.models.enums import DayCount, YieldConvention
from bondpx.models.results import Cashflow, Period
from bondpx.models.termsheet import TermSheet
from bondpx.pricing.accrued import AccruedInfo

_THIRTY_360 = frozenset({DayCount.THIRTY_360_US, DayCount.THIRTY_E_360, DayCount.THIRTY_E_360_ISDA})


@dataclass(frozen=True, slots=True)
class PriceWithDerivatives:
    dirty_price: float
    clean_price: float
    dp_dy: float
    d2p_dy2: float
    macaulay_duration: float


def _discount_exponents(
    ts: TermSheet,
    accrued: AccruedInfo,
    periods: list[Period],
    cashflows: list[Cashflow],
) -> list[tuple[float, float]]:
    """Return list of `(amount_per_100, exponent_m)` for remaining cashflows.

    Discount factor is `(1 + y / f)^(-m)` where `f = ts.effective_yield_frequency`.
    """
    settle = accrued.settlement_date
    scale = 100.0 / accrued.outstanding_notional
    f = ts.effective_yield_frequency
    cur_idx = accrued.current_period_idx or 0
    items: list[tuple[float, float]] = []

    if ts.yield_convention == YieldConvention.YF_COMPOUND or ts.frequency == 0:
        for idx in range(cur_idx, len(cashflows)):
            cf = cashflows[idx]
            p = periods[idx]
            amt = (
                cf.principal_amount
                if (idx == cur_idx and accrued.is_ex_coupon)
                else cf.total_amount
            )
            if cf.pay_date <= settle or amt == 0.0:
                continue
            if ts.frequency == 0:
                # A zero has no coupon periods: its schedule "reference period" is its whole
                # life, which ACT/ACT ICMA would count as one year. Measure time in notional
                # annual reference periods ending at maturity instead.
                ref_start, ref_end, yf_freq = add_months(p.acc_end, -12, eom=False), p.acc_end, 1
            else:
                ref_start, ref_end, yf_freq = p.ref_start, p.ref_end, ts.frequency
            t_years = year_fraction(
                settle,
                p.acc_end,
                ts.day_count,
                ref_start=ref_start,
                ref_end=ref_end,
                freq=yf_freq,
                is_maturity=(idx == len(cashflows) - 1),
            )
            items.append((amt * scale, f * t_years))
        return items

    # STREET convention: exponents counted in *regular reference periods*.
    # e_first = (yf(start_0, end_0) - yf(start_0, settle)) / yf(ref_0);
    # e_k = e_{k-1} + yf(start_k, end_k) / yf(ref_k).
    # A regular period contributes exactly 1; a stub contributes its length relative to the
    # notional regular period (ICMA reference period), matching QuantLib's ActualActual(ISMA).
    step_ratio = f / ts.frequency
    n = len(cashflows)
    e = 0.0
    for idx in range(cur_idx, n):
        p = periods[idx]
        # A full coupon period counts exactly 1 (SIFMA "N - 1 whole periods"); a stub counts
        # its length relative to the regular reference period.
        e += (
            _periods_in_reference_units(ts, p, p.acc_start, p.acc_end, idx == n - 1)
            if p.is_stub
            else 1.0
        )
        if idx == cur_idx and settle > p.acc_start:
            # Remaining fraction = period fraction - accrued fraction (SIFMA DSC = E - A).
            # Measuring [settle, end] directly is not equivalent for non-additive day counts:
            # under 30/360, Jul-31 -> Dec-07 is 127 days but Dec-07 -> Jan-31 is 54, not 53.
            e -= _periods_in_reference_units(ts, p, p.acc_start, settle, False)
        cf = cashflows[idx]
        amt = cf.principal_amount if (idx == cur_idx and accrued.is_ex_coupon) else cf.total_amount
        if cf.pay_date <= settle or amt == 0.0:
            continue
        items.append((amt * scale, e * step_ratio))
    return items


def _periods_in_reference_units(
    ts: TermSheet, p: Period, start: date, end: date, is_maturity: bool
) -> float:
    """Length of `[start, end]` measured in units of the period's regular reference period.

    For the 30/360 family the reference period is 360/frequency days by definition (SIFMA
    `E = 360 / f`), even when the period's own 30/360 length differs (e.g. Aug-30 -> Feb-28
    is 178 days). Otherwise it is the ICMA reference period measured in the day count.
    """
    if ts.day_count in _THIRTY_360:
        yf_ref = 1.0 / ts.frequency
    else:
        yf_ref = year_fraction(
            p.ref_start,
            p.ref_end,
            ts.day_count,
            ref_start=p.ref_start,
            ref_end=p.ref_end,
            freq=ts.frequency,
            is_maturity=False,
        )
    if yf_ref <= 0.0:
        return 0.0
    yf_part = year_fraction(
        start,
        end,
        ts.day_count,
        ref_start=p.ref_start,
        ref_end=p.ref_end,
        freq=ts.frequency,
        is_maturity=is_maturity,
    )
    return yf_part / yf_ref


def price_and_derivatives(
    ts: TermSheet,
    accrued: AccruedInfo,
    periods: list[Period],
    cashflows: list[Cashflow],
    ytm: float,
) -> PriceWithDerivatives:
    """Compute dirty/clean price, dP/dy, d2P/dy2, and Macaulay duration at `ytm`."""
    f = ts.effective_yield_frequency
    base = 1.0 + ytm / f
    if base <= 0.0:
        raise ValidationError(f"Yield {ytm} gives non-positive compounding base 1 + y/f = {base}")

    items = _discount_exponents(ts, accrued, periods, cashflows)
    if ts.last_period_simple and len(items) == 1:
        amt, m = items[0]
        t_years = m / f
        denom = 1.0 + ytm * t_years
        if denom <= 0.0:
            raise ValidationError(f"Yield {ytm} gives non-positive simple discount denom")
        dirty = amt / denom
        dp = -amt * t_years / (denom * denom)
        d2p = 2.0 * amt * t_years * t_years / (denom * denom * denom)
        mac = t_years
        return PriceWithDerivatives(
            dirty_price=dirty,
            clean_price=dirty - accrued.accrued_per_100,
            dp_dy=dp,
            d2p_dy2=d2p,
            macaulay_duration=mac,
        )

    dirty = 0.0
    dp = 0.0
    d2p = 0.0
    weighted_t = 0.0
    inv_base = 1.0 / base
    inv_f = 1.0 / f
    inv_f2 = inv_f * inv_f

    for amt, m in items:
        df = base ** (-m)
        pv = amt * df
        dirty += pv
        t_yr = m * inv_f
        weighted_t += t_yr * pv
        dp += -pv * (m * inv_f) * inv_base
        d2p += pv * (m * (m + 1.0) * inv_f2) * (inv_base * inv_base)

    mac = (weighted_t / dirty) if dirty > 0.0 else 0.0
    return PriceWithDerivatives(
        dirty_price=dirty,
        clean_price=dirty - accrued.accrued_per_100,
        dp_dy=dp,
        d2p_dy2=d2p,
        macaulay_duration=mac,
    )


def price_from_yield(
    ts: TermSheet,
    accrued: AccruedInfo,
    periods: list[Period],
    cashflows: list[Cashflow],
    ytm: float,
) -> tuple[float, float]:
    """Return `(clean_price, dirty_price)` per 100 face at `ytm`."""
    res = price_and_derivatives(ts, accrued, periods, cashflows, ytm)
    return res.clean_price, res.dirty_price
