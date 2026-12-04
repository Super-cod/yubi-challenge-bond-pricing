"""Backend protocol and Python reference batch backend (T-502)."""

from __future__ import annotations

import math
from collections.abc import Mapping
from datetime import date
from typing import Protocol

from bondpx.analytics.spreads import compute_spreads, dirty_price_on_curve, remaining_flows
from bondpx.conventions.calendar import Calendar
from bondpx.conventions.dates import to_serial
from bondpx.curves.curve import ZeroCurve
from bondpx.engine.marshal import marshal_batch, unmarshal_results
from bondpx.errors import BackendError, BondPxError, MarketCurveError, MarketDataError
from bondpx.models.enums import QuoteKind, ResultStatus
from bondpx.models.market import Quote
from bondpx.models.results import Cashflow, PricingResult
from bondpx.models.termsheet import TermSheet
from bondpx.pricing.accrued import compute_accrued, derive_settlement_date
from bondpx.pricing.callable import yield_to_worst
from bondpx.pricing.cashflows import build_cashflows
from bondpx.pricing.pricer import price_from_yield
from bondpx.pricing.risk import compute_risk_metrics
from bondpx.pricing.solver import solve_yield_from_dirty_price
from bondpx.schedule.generator import generate_schedule


class PricingBackend(Protocol):
    name: str

    def price_batch(
        self,
        termsheets: list[TermSheet],
        quotes_by_id: dict[str, Quote],
        calendars: dict[str, Calendar],
        as_of: date,
        explicit_settlement: date | None,
        curves: Mapping[str, ZeroCurve],
    ) -> list[PricingResult]: ...


def needs_python(ts: TermSheet, quote: Quote | None) -> bool:
    """True when a row needs capabilities only the Python core has (calls, curves)."""
    return bool(ts.calls) or (quote is not None and quote.curve_id is not None)


def price_one_python(
    ts: TermSheet,
    quote: Quote | None,
    cal: Calendar,
    as_of: date,
    explicit_settlement: date | None,
    *,
    curves: Mapping[str, ZeroCurve] | None = None,
    backend_label: str = "python",
    extra_warnings: tuple[str, ...] = (),
) -> tuple[PricingResult, list[Cashflow]]:
    """Price a single bond using the Python reference core.

    Quote dispatch: CLEAN/DIRTY price -> yield; YIELD -> price; Z_SPREAD -> curve price ->
    yield. When the quote names a `curve_id`, Z/G/I spreads are computed against that curve.
    Callable bonds additionally get yield-to-worst; for non-callables YTW = YTM.
    """
    if quote is None:
        return (
            PricingResult(
                bond_id=ts.bond_id,
                status=ResultStatus.ERROR,
                error_code="E_MARKET_MISSING_QUOTE",
                error_message=f"No quote found for bond_id={ts.bond_id!r}",
                backend=backend_label,
            ),
            [],
        )

    try:
        settle = (
            explicit_settlement
            if explicit_settlement is not None
            else derive_settlement_date(as_of, ts.settlement_lag, cal)
        )
        periods = generate_schedule(ts, cal)
        cfs = build_cashflows(ts, cal, periods)
        acc = compute_accrued(ts, settle, cal, periods, cfs)

        warnings: list[str] = list(extra_warnings)
        if cal.is_beyond_horizon(to_serial(ts.maturity_date)):
            warnings.append("W_CALENDAR_HORIZON")

        curve: ZeroCurve | None = None
        if quote.curve_id is not None:
            curve = (curves or {}).get(quote.curve_id)
            if curve is None:
                raise MarketCurveError(
                    f"Quote references unknown or invalid curve {quote.curve_id!r}",
                    context={"bond_id": ts.bond_id},
                )

        if quote.kind == QuoteKind.YIELD:
            ytm = quote.value
            clean, dirty = price_from_yield(ts, acc, periods, cfs, ytm)
        elif quote.kind == QuoteKind.CLEAN_PRICE:
            clean = quote.value
            dirty = clean + acc.accrued_per_100
            ytm = solve_yield_from_dirty_price(ts, acc, periods, cfs, dirty)
        elif quote.kind == QuoteKind.DIRTY_PRICE:
            dirty = quote.value
            clean = dirty - acc.accrued_per_100
            ytm = solve_yield_from_dirty_price(ts, acc, periods, cfs, dirty)
        elif quote.kind == QuoteKind.Z_SPREAD:
            assert curve is not None  # guaranteed by Quote validation (Z_SPREAD needs curve_id)
            dirty = dirty_price_on_curve(remaining_flows(acc, cfs), settle, curve, quote.value)
            clean = dirty - acc.accrued_per_100
            ytm = solve_yield_from_dirty_price(ts, acc, periods, cfs, dirty)
        else:
            raise MarketDataError(f"Unsupported quote kind: {quote.kind}")

        ytw = ytm
        if ts.calls:
            ytw = yield_to_worst(ts, acc, periods, cfs, dirty, ytm).ytw

        z_spread = g_spread = math.nan
        if curve is not None:
            spreads = compute_spreads(
                remaining_flows(acc, cfs),
                settle,
                ts.maturity_date,
                curve,
                dirty,
                ytm,
                ts.effective_yield_frequency,
            )
            z_spread, g_spread = spreads.z_spread, spreads.g_spread
            if not curve.has_par_quotes:
                warnings.append("W_NO_PAR_CURVE")

        risk = compute_risk_metrics(ts, acc, periods, cfs, ytm)
        return (
            PricingResult(
                bond_id=ts.bond_id,
                status=ResultStatus.OK,
                warnings=tuple(sorted(set(warnings))),
                settlement_date=settle,
                outstanding_notional=acc.outstanding_notional,
                clean_price=clean,
                dirty_price=dirty,
                accrued_interest=acc.accrued_per_100,
                ytm=ytm,
                ytw=ytw,
                z_spread=z_spread,
                g_spread=g_spread,
                macaulay_duration=risk.macaulay_duration,
                modified_duration=risk.modified_duration,
                convexity=risk.convexity,
                dv01=risk.dv01,
                yield_elasticity=risk.yield_elasticity,
                next_coupon_date=acc.next_coupon_date,
                prev_coupon_date=acc.prev_coupon_date,
                backend=backend_label,
            ),
            cfs,
        )
    except BondPxError as exc:
        return (
            PricingResult(
                bond_id=ts.bond_id,
                status=ResultStatus.ERROR,
                error_code=exc.code,
                error_message=exc.message,
                backend=backend_label,
            ),
            [],
        )


def _calendar_for(ts: TermSheet, calendars: Mapping[str, Calendar]) -> Calendar:
    return calendars.get(ts.calendar) or calendars.get("WEEKENDS_ONLY") or Calendar()


class PythonBatchBackend:
    """Serial Python reference backend (source of truth; supports calls and curves)."""

    name: str = "python"

    def price_batch(
        self,
        termsheets: list[TermSheet],
        quotes_by_id: dict[str, Quote],
        calendars: dict[str, Calendar],
        as_of: date,
        explicit_settlement: date | None,
        curves: Mapping[str, ZeroCurve],
    ) -> list[PricingResult]:
        return [
            price_one_python(
                ts,
                quotes_by_id.get(ts.bond_id),
                _calendar_for(ts, calendars),
                as_of,
                explicit_settlement,
                curves=curves,
                backend_label=self.name,
            )[0]
            for ts in termsheets
        ]


class RustBatchBackend:
    """Parallel Rust/PyO3/Rayon backend (T-413). No calls or curves: see `needs_python`."""

    name: str = "rust"

    def price_batch(
        self,
        termsheets: list[TermSheet],
        quotes_by_id: dict[str, Quote],
        calendars: dict[str, Calendar],
        as_of: date,
        explicit_settlement: date | None,
        curves: Mapping[str, ZeroCurve],
    ) -> list[PricingResult]:
        del curves  # the Rust core has no curve engine; rows needing one are routed away
        try:
            from bondpx import _core  # type: ignore[attr-defined]
        except ImportError as exc:
            raise BackendError(f"Rust core extension unavailable: {exc}") from exc

        cols = marshal_batch(termsheets, quotes_by_id, calendars, as_of, explicit_settlement)
        raw_out = _core.price_batch(cols)
        results = unmarshal_results(termsheets, raw_out, backend_label=self.name)
        # Rust has no call logic: YTW = YTM when no call remains after settlement (routing
        # sends callable rows to Python; otherwise YTW stays NaN rather than a wrong number).
        return [
            r.model_copy(update={"ytw": r.ytm})
            if r.status == ResultStatus.OK
            and r.settlement_date is not None
            and all(c.call_date <= r.settlement_date for c in ts.calls)
            else r
            for ts, r in zip(termsheets, results, strict=True)
        ]


def rust_available() -> bool:
    try:
        from bondpx import _core  # type: ignore[attr-defined]
    except ImportError:
        return False
    return hasattr(_core, "price_batch")


def resolve_backend(requested: str) -> str:
    """Map `auto|rust|python` to a concrete backend name (explicit `rust` must exist)."""
    if requested == "auto":
        return "rust" if rust_available() else "python"
    if requested == "rust" and not rust_available():
        raise BackendError("BONDPX backend 'rust' requested but the Rust core is not built")
    if requested not in ("rust", "python"):
        raise BackendError(f"Unknown backend {requested!r} (expected auto|rust|python)")
    return requested


def price_portfolio(
    termsheets: list[TermSheet],
    quotes_by_id: dict[str, Quote],
    calendars: dict[str, Calendar],
    as_of: date,
    explicit_settlement: date | None,
    curves: Mapping[str, ZeroCurve],
    backend: str,
) -> list[PricingResult]:
    """Price `termsheets` with capability routing; results are in input order.

    With the Rust backend, rows that need calls or a curve (`needs_python`) are priced by
    the Python core and tagged `W_BACKEND_FALLBACK`; everything else goes to Rust.
    """
    py = PythonBatchBackend()
    if backend == "python":
        return py.price_batch(
            termsheets, quotes_by_id, calendars, as_of, explicit_settlement, curves
        )

    rs_idx: list[int] = []
    py_idx: list[int] = []
    for i, ts in enumerate(termsheets):
        (py_idx if needs_python(ts, quotes_by_id.get(ts.bond_id)) else rs_idx).append(i)

    merged: list[PricingResult | None] = [None] * len(termsheets)
    if rs_idx:
        rs_res = RustBatchBackend().price_batch(
            [termsheets[i] for i in rs_idx],
            quotes_by_id,
            calendars,
            as_of,
            explicit_settlement,
            curves,
        )
        for i, r in zip(rs_idx, rs_res, strict=True):
            merged[i] = r
    if py_idx:
        py_res = py.price_batch(
            [termsheets[i] for i in py_idx],
            quotes_by_id,
            calendars,
            as_of,
            explicit_settlement,
            curves,
        )
        for i, r in zip(py_idx, py_res, strict=True):
            merged[i] = r.model_copy(
                update={"warnings": tuple(sorted({*r.warnings, "W_BACKEND_FALLBACK"}))}
            )
    out = [r for r in merged if r is not None]
    assert len(out) == len(termsheets)
    return out


def build_cashflow_table(
    termsheets: list[TermSheet], calendars: Mapping[str, Calendar]
) -> list[Cashflow]:
    """Full contractual cash-flow schedule for every bond (output file; backend-independent).

    Bonds whose schedule cannot be built are skipped here; their pricing row already
    carries the error.
    """
    out: list[Cashflow] = []
    for ts in termsheets:
        cal = _calendar_for(ts, calendars)
        try:
            out.extend(build_cashflows(ts, cal, generate_schedule(ts, cal)))
        except BondPxError:
            continue
    return out
