"""Analytic duration, convexity, DV01, and price-yield elasticity (T-310)."""

from __future__ import annotations

from dataclasses import dataclass

from bondpx.models.results import Cashflow, Period
from bondpx.models.termsheet import TermSheet
from bondpx.pricing.accrued import AccruedInfo
from bondpx.pricing.pricer import price_and_derivatives


@dataclass(frozen=True, slots=True)
class RiskMetrics:
    macaulay_duration: float
    modified_duration: float
    convexity: float
    dv01: float
    yield_elasticity: float


def compute_risk_metrics(
    ts: TermSheet,
    accrued: AccruedInfo,
    periods: list[Period],
    cashflows: list[Cashflow],
    ytm: float,
) -> RiskMetrics:
    """Compute analytic risk measures from `price_and_derivatives`."""
    res = price_and_derivatives(ts, accrued, periods, cashflows, ytm)
    dirty = res.dirty_price
    mac = res.macaulay_duration
    # Modified duration = -(dP/dy)/P. Valid for every discounting branch (periodic,
    # YF-compound, simple last period); `Mac / (1 + y/f)` only holds for periodic compounding.
    mod = (-res.dp_dy / dirty) if dirty > 0.0 else 0.0
    conv = (res.d2p_dy2 / dirty) if dirty > 0.0 else 0.0
    dv01 = -res.dp_dy * 0.0001 * (accrued.outstanding_notional / 100.0)
    elasticity = -mod * ytm
    return RiskMetrics(
        macaulay_duration=mac,
        modified_duration=mod,
        convexity=conv,
        dv01=dv01,
        yield_elasticity=elasticity,
    )
