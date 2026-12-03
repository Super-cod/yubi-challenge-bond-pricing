"""Yield-to-maturity solver using Newton-Raphson with Brent fallback (T-309)."""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass

from bondpx.errors import SolverError
from bondpx.models.results import Cashflow, Period
from bondpx.models.termsheet import TermSheet
from bondpx.pricing.accrued import AccruedInfo
from bondpx.pricing.pricer import price_and_derivatives


def brent_solve(
    fn: Callable[[float], float],
    a: float,
    b: float,
    *,
    tol: float = 1e-12,
    max_iter: int = 100,
) -> float:
    """Find a root of `fn` on `[a, b]` using Brent's method."""
    fa = fn(a)
    fb = fn(b)
    if fa == 0.0:
        return a
    if fb == 0.0:
        return b
    if fa * fb > 0.0:
        raise SolverError(f"Brent bracket [{a}, {b}] does not straddle zero (fa={fa}, fb={fb})")

    c = a
    fc = fa
    d = b - a
    e = d

    for _ in range(max_iter):
        if fb * fc > 0.0:
            c = a
            fc = fa
            d = b - a
            e = d
        if abs(fc) < abs(fb):
            a, b, c = b, c, b
            fa, fb, fc = fb, fc, fb

        tol1 = 2.0 * 2.220446049250313e-16 * abs(b) + 0.5 * tol
        xm = 0.5 * (c - b)
        if abs(xm) <= tol1 or fb == 0.0:
            return b

        if abs(e) >= tol1 and abs(fa) > abs(fb):
            s = fb / fa
            if a == c:
                p = 2.0 * xm * s
                q = 1.0 - s
            else:
                q = fa / fc
                r = fb / fc
                p = s * (2.0 * xm * q * (q - r) - (b - a) * (r - 1.0))
                q = (q - 1.0) * (r - 1.0) * (s - 1.0)
            if p > 0.0:
                q = -q
            p = abs(p)
            min1 = 3.0 * xm * q - abs(tol1 * q)
            min2 = abs(e * q)
            if 2.0 * p < (min1 if min1 < min2 else min2):
                e = d
                d = p / q
            else:
                d = xm
                e = d
        else:
            d = xm
            e = d

        a = b
        fa = fb
        b += d if abs(d) > tol1 else math.copysign(tol1, xm)
        fb = fn(b)

    raise SolverError("Brent solver exceeded maximum iterations")


@dataclass(frozen=True, slots=True)
class YieldSolution:
    ytm: float
    iterations: int
    method: str  # "NEWTON" or "BRENT"


def solve_yield_detailed(
    ts: TermSheet,
    accrued: AccruedInfo,
    periods: list[Period],
    cashflows: list[Cashflow],
    target_dirty_price: float,
    *,
    tol: float = 1e-12,
    wide: bool = False,
) -> YieldSolution:
    """Solve YTM from `target_dirty_price` (Newton-Raphson with Brent fallback).

    Newton starts at the coupon rate (7% for zeros). It hands over to Brent on
    `[lo, 5.0]` if a step leaves the bracket, the derivative vanishes, or it fails to
    converge in 50 steps. The initial guess is a fixed starting point for the iteration,
    not an assumed answer: the result is the root to `tol`, independent of the guess.

    `wide=True` searches the whole admissible domain `(-0.99 f, 100]`. It is used for
    yield-to-call, where a call weeks away at a price far from market gives a legitimately
    extreme annualised yield.
    """
    if target_dirty_price <= 0.0:
        raise SolverError(f"Target dirty price must be > 0, got {target_dirty_price}")

    f = ts.effective_yield_frequency
    if wide:
        lo, hi = -0.99 * f + 1e-6, 100.0
    else:
        lo = max(-0.99 * f + 1e-6, -0.5)
        hi = 5.0  # 500%: SYSTEM_ARCHITECTURE §3.8 bracket

    # 1. Newton-Raphson
    y = ts.coupon_rate if ts.coupon_rate > 0.0 else 0.07
    for it in range(1, 51):
        if y <= -f:
            break
        res = price_and_derivatives(ts, accrued, periods, cashflows, y)
        diff = res.dirty_price - target_dirty_price
        if abs(diff) <= tol:
            return YieldSolution(y, it, "NEWTON")
        if abs(res.dp_dy) < 1e-18:
            break
        y_next = y - diff / res.dp_dy
        if not math.isfinite(y_next) or y_next < lo or y_next > hi:
            break
        if abs(y_next - y) <= tol:
            return YieldSolution(y_next, it, "NEWTON")
        y = y_next

    # 2. Brent fallback
    calls = 0

    def obj(rate: float) -> float:
        nonlocal calls
        calls += 1
        return price_and_derivatives(ts, accrued, periods, cashflows, rate).dirty_price - (
            target_dirty_price
        )

    root = brent_solve(obj, lo, hi, tol=tol, max_iter=100)
    return YieldSolution(root, calls, "BRENT")


def solve_yield_from_dirty_price(
    ts: TermSheet,
    accrued: AccruedInfo,
    periods: list[Period],
    cashflows: list[Cashflow],
    target_dirty_price: float,
    *,
    tol: float = 1e-12,
) -> float:
    """Solve YTM from `target_dirty_price`; see `solve_yield_detailed`."""
    return solve_yield_detailed(ts, accrued, periods, cashflows, target_dirty_price, tol=tol).ytm
