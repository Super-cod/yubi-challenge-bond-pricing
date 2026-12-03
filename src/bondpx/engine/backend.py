"""Backend protocol and Python reference batch backend (T-502)."""

from __future__ import annotations

from datetime import date
from typing import Protocol

from bondpx.conventions.calendar import Calendar
from bondpx.conventions.dates import to_serial
from bondpx.engine.marshal import marshal_batch, unmarshal_results
from bondpx.errors import BackendError, BondPxError, MarketDataError
from bondpx.models.enums import QuoteKind, ResultStatus
from bondpx.models.market import Quote
from bondpx.models.results import Cashflow, PricingResult
from bondpx.models.termsheet import TermSheet
from bondpx.pricing.accrued import compute_accrued, derive_settlement_date
from bondpx.pricing.cashflows import build_cashflows
from bondpx.pricing.pricer import price_from_yield
from bondpx.pricing.risk import compute_risk_metrics
from bondpx.pricing.solver import solve_yield_from_dirty_price
from bondpx.schedule.generator import generate_schedule


class PricingBackend(Protocol):
    name: str
    capabilities: frozenset[str]

    def price_batch(
        self,
        termsheets: list[TermSheet],
        quotes_by_id: dict[str, Quote],
        calendars: dict[str, Calendar],
        as_of: date,
        explicit_settlement: date | None,
    ) -> tuple[list[PricingResult], list[Cashflow]]: ...


def price_one_python(
    ts: TermSheet,
    quote: Quote | None,
    cal: Calendar,
    as_of: date,
    explicit_settlement: date | None,
    *,
    backend_label: str = "python",
    extra_warnings: tuple[str, ...] = (),
) -> tuple[PricingResult, list[Cashflow]]:
    """Price a single bond using the Python reference core."""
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
            # Flat approximation fallback when curve bootstrap is not supplied
            ytm = 0.068 + quote.value
            clean, dirty = price_from_yield(ts, acc, periods, cfs, ytm)
            warnings.append("W_NO_PAR_CURVE")
        else:
            raise MarketDataError(f"Unsupported quote kind: {quote.kind}")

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


class PythonBatchBackend:
    """Serial Python reference backend (source of truth)."""

    name: str = "python"
    capabilities: frozenset[str] = frozenset(
        {"bullet", "zero", "step_up", "amortizing", "callable", "curve"}
    )

    def price_batch(
        self,
        termsheets: list[TermSheet],
        quotes_by_id: dict[str, Quote],
        calendars: dict[str, Calendar],
        as_of: date,
        explicit_settlement: date | None,
    ) -> tuple[list[PricingResult], list[Cashflow]]:
        results: list[PricingResult] = []
        all_cfs: list[Cashflow] = []
        default_cal = calendars.get("WEEKENDS_ONLY", Calendar())
        for ts in termsheets:
            cal = calendars.get(ts.calendar, default_cal)
            res, cfs = price_one_python(
                ts,
                quotes_by_id.get(ts.bond_id),
                cal,
                as_of,
                explicit_settlement,
                backend_label=self.name,
            )
            results.append(res)
            all_cfs.extend(cfs)
        return results, all_cfs


class RustBatchBackend:
    """Parallel Rust/PyO3/Rayon backend (T-413)."""

    name: str = "rust"
    capabilities: frozenset[str] = frozenset({"bullet", "zero", "step_up", "amortizing"})

    def price_batch(
        self,
        termsheets: list[TermSheet],
        quotes_by_id: dict[str, Quote],
        calendars: dict[str, Calendar],
        as_of: date,
        explicit_settlement: date | None,
    ) -> tuple[list[PricingResult], list[Cashflow]]:
        try:
            from bondpx import _core  # type: ignore[attr-defined]
        except ImportError as exc:
            raise BackendError(f"Rust core extension unavailable: {exc}") from exc

        cols = marshal_batch(termsheets, quotes_by_id, calendars, as_of, explicit_settlement)
        raw_out = _core.price_batch(cols)
        results = unmarshal_results(termsheets, raw_out, backend_label=self.name)
        return results, []

