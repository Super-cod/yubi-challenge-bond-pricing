"""Bond price and analytic yield derivatives from yield (T-307, T-308)."""

from __future__ import annotations

from dataclasses import dataclass

from bondpx.conventions.daycount import year_fraction
from bondpx.errors import ValidationError
from bondpx.models.enums import YieldConvention
from bondpx.models.results import Cashflow, Period
from bondpx.models.termsheet import TermSheet
from bondpx.pricing.accrued import AccruedInfo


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
            t_years = year_fraction(
                settle,
                p.acc_end,
                ts.day_count,
                ref_start=p.ref_start,
                ref_end=p.ref_end,
                freq=ts.frequency if ts.frequency > 0 else 1,
                is_maturity=(idx == len(cashflows) - 1),
            )
            items.append((amt * scale, f * t_years))
        return items

    # STREET convention: periodic compounding at coupon/yield frequency
    p0 = periods[cur_idx]
    yf_full = year_fraction(
        p0.acc_start,
        p0.acc_end,
        ts.day_count,
        ref_start=p0.ref_start,
        ref_end=p0.ref_end,
        freq=ts.frequency,
        is_maturity=(cur_idx == len(cashflows) - 1),
    )
    yf_rem = year_fraction(
        max(settle, p0.acc_start),
        p0.acc_end,
        ts.day_count,
        ref_start=p0.ref_start,
        ref_end=p0.ref_end,
        freq=ts.frequency,
        is_maturity=(cur_idx == len(cashflows) - 1),
    )
    w = (yf_rem / yf_full) if yf_full > 0.0 else 0.0
    step_ratio = f / ts.frequency

    for offset, idx in enumerate(range(cur_idx, len(cashflows))):
        cf = cashflows[idx]
        amt = cf.principal_amount if (idx == cur_idx and accrued.is_ex_coupon) else cf.total_amount
        if cf.pay_date <= settle or amt == 0.0:
            continue
        m = (w + offset) * step_ratio
        items.append((amt * scale, m))
    return items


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
