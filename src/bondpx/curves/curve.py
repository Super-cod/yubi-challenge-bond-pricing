"""Zero curve, interpolation and curve construction from market specs (T-312, T-313).

Conventions (SYSTEM_ARCHITECTURE Â§3.7):
- Curve time `t` is ACT/365F years from the curve's `as_of` date.
- Zero rates are continuously compounded: `DF(t) = exp(-z(t) * t)`.
- Interpolation is either linear in zero rate (`LINEAR_ZERO`) or linear in `ln DF`
  (`LOG_LINEAR_DF`). Extrapolation is flat in zero rate on both ends.
- `PAR_YIELDS` curves are bootstrapped: pillars <= 1y are simple money-market rates;
  longer pillars are semi-annual par bonds, solved one pillar at a time with Brent so that
  every input instrument reprices to par.
"""

from __future__ import annotations

import math
from bisect import bisect_right
from dataclasses import dataclass, replace
from datetime import date

from bondpx.errors import MarketCurveError, SolverError
from bondpx.models.enums import CurveType, InterpolationMethod
from bondpx.models.market import CurveSpec

_MONEY_MARKET_MAX_T = 1.0
_PAR_COUPON_INTERVAL = 0.5


def curve_time(as_of: date, d: date) -> float:
    """ACT/365F year fraction from the curve date `as_of` to `d` (negative if before)."""
    return (d - as_of).days / 365.0


@dataclass(frozen=True, slots=True)
class ZeroCurve:
    """Continuously-compounded zero curve on strictly increasing pillar times."""

    curve_id: str
    as_of: date
    times: tuple[float, ...]
    zeros: tuple[float, ...]
    method: InterpolationMethod = InterpolationMethod.LINEAR_ZERO
    par_times: tuple[float, ...] = ()
    par_rates: tuple[float, ...] = ()

    def __post_init__(self) -> None:
        if not self.times or len(self.times) != len(self.zeros):
            raise MarketCurveError(f"Curve {self.curve_id!r}: pillar times/zeros mismatch")
        if any(t <= 0.0 for t in self.times):
            raise MarketCurveError(f"Curve {self.curve_id!r}: pillar times must be > 0")
        if any(b <= a for a, b in zip(self.times, self.times[1:], strict=False)):
            raise MarketCurveError(f"Curve {self.curve_id!r}: pillar times must increase")
        if not all(math.isfinite(z) for z in self.zeros):
            raise MarketCurveError(f"Curve {self.curve_id!r}: zero rates must be finite")

    @property
    def has_par_quotes(self) -> bool:
        return bool(self.par_times)

    def zero(self, t: float) -> float:
        """Continuously-compounded zero rate at time `t` (flat extrapolation)."""
        ts, zs = self.times, self.zeros
        if t <= ts[0]:
            return zs[0]
        if t >= ts[-1]:
            return zs[-1]
        i = bisect_right(ts, t)  # ts[i-1] < t < ts[i]  (t == ts[i-1] handled by weights)
        t0, t1 = ts[i - 1], ts[i]
        z0, z1 = zs[i - 1], zs[i]
        w = (t - t0) / (t1 - t0)
        if self.method == InterpolationMethod.LINEAR_ZERO:
            return z0 + w * (z1 - z0)
        # LOG_LINEAR_DF: interpolate ln DF = -z t linearly in t.
        ln_df = -(z0 * t0) + w * (-(z1 * t1) + z0 * t0)
        return -ln_df / t

    def df(self, t: float) -> float:
        """Discount factor from `as_of` to time `t` (1.0 for t <= 0)."""
        if t <= 0.0:
            return 1.0
        return math.exp(-self.zero(t) * t)

    def par_yield(self, t: float) -> float:
        """Linearly interpolated input par yield at `t` (flat extrapolation)."""
        if not self.par_times:
            raise MarketCurveError(f"Curve {self.curve_id!r} was not built from par yields")
        ts, rs = self.par_times, self.par_rates
        if t <= ts[0]:
            return rs[0]
        if t >= ts[-1]:
            return rs[-1]
        i = bisect_right(ts, t)
        w = (t - ts[i - 1]) / (ts[i] - ts[i - 1])
        return rs[i - 1] + w * (rs[i] - rs[i - 1])

    def shifted(self, dz: float) -> ZeroCurve:
        """Parallel shift of all zero rates by `dz` (for effective-duration bumps)."""
        return replace(self, zeros=tuple(z + dz for z in self.zeros))


def _par_coupon_times(t: float) -> list[tuple[float, float]]:
    """Coupon `(time, accrual)` pairs of a semi-annual par bond maturing at `t`.

    Generated backward from maturity; the first period is a short stub if `t` is not a
    multiple of 0.5y.
    """
    times: list[float] = []
    k = 0
    while True:
        tk = t - k * _PAR_COUPON_INTERVAL
        if tk <= 1e-12:
            break
        times.append(tk)
        k += 1
    times.reverse()
    out: list[tuple[float, float]] = []
    prev = 0.0
    for tk in times:
        out.append((tk, tk - prev))
        prev = tk
    return out


def _par_bond_value(curve: ZeroCurve, t: float, rate: float) -> float:
    """Value (per 1 notional) of a par bond with coupon `rate` maturing at `t`."""
    if t <= _MONEY_MARKET_MAX_T:
        return (1.0 + rate * t) * curve.df(t)
    total = 0.0
    for tk, acc in _par_coupon_times(t):
        total += rate * acc * curve.df(tk)
    return total + curve.df(t)


def bootstrap_par_curve(spec: CurveSpec, as_of: date) -> tuple[ZeroCurve, float]:
    """Bootstrap a zero curve from par yields. Returns `(curve, max_reprice_error)`."""
    from bondpx.pricing.solver import brent_solve  # local import: avoid cycle

    times: list[float] = []
    zeros: list[float] = []
    par_t = tuple(p.tenor_years for p in spec.pillars)
    par_r = tuple(p.rate for p in spec.pillars)

    for pillar in spec.pillars:
        t, r = pillar.tenor_years, pillar.rate
        if t <= _MONEY_MARKET_MAX_T:
            base = 1.0 + r * t
            if base <= 0.0:
                raise MarketCurveError(f"Curve {spec.curve_id!r}: invalid money-market rate {r}")
            times.append(t)
            zeros.append(math.log(base) / t)
            continue

        def residual(z: float, t: float = t, r: float = r) -> float:
            trial = ZeroCurve(spec.curve_id, as_of, (*times, t), (*zeros, z), spec.interpolation)
            return _par_bond_value(trial, t, r) - 1.0

        try:
            z_t = brent_solve(residual, -0.5, 2.0, tol=1e-15, max_iter=200)
        except SolverError as exc:
            raise MarketCurveError(
                f"Curve {spec.curve_id!r}: bootstrap failed at {t}y: {exc.message}"
            ) from exc
        times.append(t)
        zeros.append(z_t)

    curve = ZeroCurve(
        spec.curve_id, as_of, tuple(times), tuple(zeros), spec.interpolation, par_t, par_r
    )
    max_err = max(
        abs(_par_bond_value(curve, t, r) - 1.0) for t, r in zip(par_t, par_r, strict=True)
    )
    return curve, max_err


def build_curve(spec: CurveSpec, as_of: date) -> ZeroCurve:
    """Construct a `ZeroCurve` from a market `CurveSpec`."""
    times = tuple(p.tenor_years for p in spec.pillars)
    if spec.type == CurveType.PAR_YIELDS:
        curve, _ = bootstrap_par_curve(spec, as_of)
        return curve
    if spec.type == CurveType.ZERO_RATES:
        return ZeroCurve(
            spec.curve_id, as_of, times, tuple(p.rate for p in spec.pillars), spec.interpolation
        )
    if spec.type == CurveType.DISCOUNT_FACTORS:
        zeros: list[float] = []
        for p in spec.pillars:
            if p.rate <= 0.0:
                raise MarketCurveError(
                    f"Curve {spec.curve_id!r}: discount factor must be > 0, got {p.rate}"
                )
            zeros.append(-math.log(p.rate) / p.tenor_years)
        return ZeroCurve(spec.curve_id, as_of, times, tuple(zeros), spec.interpolation)
    raise MarketCurveError(f"Unsupported curve type: {spec.type}")
