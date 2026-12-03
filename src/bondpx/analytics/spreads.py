"""Curve pricing, Z-spread, G-spread and I-spread (T-314, T-315).

All values are per 100 of outstanding notional at settlement, consistent with the
yield pricer. Curve pricing discounts to the *settlement* date:

    P_dirty(z) = sum_i CF_i * DF(t_i) * exp(-z * (t_i - t_s)) / DF(t_s)

where times are ACT/365F from the curve date. Cash flows paid on or before settlement,
and the current coupon when the bond is ex-coupon, are excluded (same rule as the pricer).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date

from bondpx.curves.curve import ZeroCurve, curve_time
from bondpx.errors import MarketCurveError, SolverError
from bondpx.models.results import Cashflow
from bondpx.pricing.accrued import AccruedInfo
from bondpx.pricing.solver import brent_solve

_Z_LO = -0.2
_Z_HI = 2.0


@dataclass(frozen=True, slots=True)
class Spreads:
    z_spread: float
    g_spread: float  # NaN when the curve has no par quotes
    i_spread: float


def remaining_flows(accrued: AccruedInfo, cashflows: list[Cashflow]) -> list[tuple[float, date]]:
    """`(amount_per_100, pay_date)` for every flow the buyer receives after settlement."""
    settle = accrued.settlement_date
    scale = 100.0 / accrued.outstanding_notional
    cur_idx = accrued.current_period_idx or 0
    out: list[tuple[float, date]] = []
    for idx in range(cur_idx, len(cashflows)):
        cf = cashflows[idx]
        amt = cf.principal_amount if (idx == cur_idx and accrued.is_ex_coupon) else cf.total_amount
        if cf.pay_date <= settle or amt == 0.0:
            continue
        out.append((amt * scale, cf.pay_date))
    return out


def dirty_price_on_curve(
    flows: list[tuple[float, date]], settle: date, curve: ZeroCurve, z_spread: float
) -> float:
    """Dirty price per 100 at `settle` from `curve` plus a continuous `z_spread`."""
    t_s = curve_time(curve.as_of, settle)
    if t_s < 0.0:
        raise MarketCurveError(
            f"Settlement {settle} is before curve date {curve.as_of} for curve {curve.curve_id!r}"
        )
    df_s = curve.df(t_s)
    total = 0.0
    for amt, pay in flows:
        t_i = curve_time(curve.as_of, pay)
        total += amt * curve.df(t_i) * math.exp(-z_spread * (t_i - t_s))
    return total / df_s


def z_spread_from_dirty(
    flows: list[tuple[float, date]], settle: date, curve: ZeroCurve, target_dirty: float
) -> float:
    """Solve the continuous Z-spread that reprices `flows` to `target_dirty`."""
    if target_dirty <= 0.0:
        raise SolverError(f"Target dirty price must be > 0, got {target_dirty}")

    def obj(z: float) -> float:
        return dirty_price_on_curve(flows, settle, curve, z) - target_dirty

    return brent_solve(obj, _Z_LO, _Z_HI, tol=1e-13, max_iter=200)


def compute_spreads(
    flows: list[tuple[float, date]],
    settle: date,
    maturity: date,
    curve: ZeroCurve,
    dirty: float,
    ytm: float,
    yield_frequency: int,
) -> Spreads:
    """Z-spread (solved), G-spread (vs interpolated par yield) and I-spread (vs zero rate).

    G- and I-spreads compare the bond's YTM with the benchmark at the bond's maturity
    (time from the curve date). The zero rate is converted from continuous to the bond's
    yield compounding `k` so both sides use the same basis: `k * (exp(z / k) - 1)`.
    """
    z = z_spread_from_dirty(flows, settle, curve, dirty)
    t_mat = curve_time(curve.as_of, maturity)
    g = ytm - curve.par_yield(t_mat) if curve.has_par_quotes else math.nan
    k = float(yield_frequency)
    zero_k = k * (math.exp(curve.zero(t_mat) / k) - 1.0)
    return Spreads(z_spread=z, g_spread=g, i_spread=ytm - zero_k)
