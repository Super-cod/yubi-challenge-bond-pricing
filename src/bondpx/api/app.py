"""FastAPI application, security middleware, and v1 routes (T-506..T-509)."""

from __future__ import annotations

import hashlib
import hmac
import logging
import math
import re
import time
import uuid
from dataclasses import dataclass
from datetime import date
from typing import Any

from fastapi import FastAPI, Query, Request
from fastapi.responses import JSONResponse

from bondpx.analytics.elasticity import estimate_demand_elasticity
from bondpx.analytics.spreads import compute_spreads, dirty_price_on_curve, remaining_flows
from bondpx.api.errors import problem_response, register_exception_handlers
from bondpx.api.schemas import (
    BatchPriceRequest,
    BootstrapCurveRequest,
    CalendarInput,
    DemandElasticityRequest,
    PriceRequest,
    ScheduleRequest,
    SpreadsRequest,
    TermSheetInput,
    YieldRequest,
    parse_enum_names,
    to_curve_spec,
)
from bondpx.config import load_config
from bondpx.conventions.calendar import Calendar
from bondpx.curves.curve import ZeroCurve, bootstrap_par_curve, build_curve
from bondpx.engine.backend import price_portfolio, resolve_backend
from bondpx.engine.facade import build_curves, duplicate_quote_error, index_quotes
from bondpx.errors import ValidationError
from bondpx.io.loaders import TradeRecord, _coerce_json_termsheet, parse_market_snapshot
from bondpx.models.enums import ResultStatus
from bondpx.models.market import CalendarSpec
from bondpx.models.results import Cashflow, Period
from bondpx.models.termsheet import TermSheet
from bondpx.pricing.accrued import AccruedInfo, compute_accrued
from bondpx.pricing.callable import yield_to_worst
from bondpx.pricing.cashflows import build_cashflows
from bondpx.pricing.pricer import price_from_yield
from bondpx.pricing.risk import compute_risk_metrics
from bondpx.pricing.solver import solve_yield_detailed, solve_yield_from_dirty_price
from bondpx.schedule.generator import generate_schedule
from bondpx.version import __version__

_REQ_ID_RE = re.compile(r"^[A-Za-z0-9-]{1,64}$")
_BUMP = 1e-4  # 1 bp, for effective duration/convexity
_PYTHON_BATCH_CAP = 10_000  # the Python core holds the GIL (SYSTEM_ARCHITECTURE §5.2)
_CURVE_ORIGIN = date(1970, 1, 1)


@dataclass(frozen=True, slots=True)
class _Bond:
    ts: TermSheet
    periods: list[Period]
    cfs: list[Cashflow]
    acc: AccruedInfo


def _iso(d: date | None) -> str | None:
    return d.isoformat() if d is not None else None


def _prepare(inp: TermSheetInput, calendars: dict[str, CalendarInput], settle: date) -> _Bond:
    ts = _to_termsheet(inp)
    cals = _to_calendars(calendars)
    cal = cals.get(ts.calendar, cals["WEEKENDS_ONLY"])
    periods = generate_schedule(ts, cal)
    cfs = build_cashflows(ts, cal, periods)
    return _Bond(ts, periods, cfs, compute_accrued(ts, settle, cal, periods, cfs))


def _curve_from(raw: dict[str, Any], default_as_of: date) -> ZeroCurve:
    """Build a curve from a request; curve times run from `as_of` (default: settlement)."""
    try:
        as_of = date.fromisoformat(str(raw["as_of"])) if raw.get("as_of") else default_as_of
        spec = to_curve_spec({k: v for k, v in raw.items() if k != "as_of"})
    except (KeyError, TypeError, ValueError) as exc:
        raise ValidationError(f"Invalid curve: {type(exc).__name__}: {exc}") from exc
    return build_curve(spec, as_of)


def _to_termsheet(inp: TermSheetInput) -> TermSheet:
    raw = inp.model_dump(exclude_none=True)
    return TermSheet.model_validate(_coerce_json_termsheet(raw))


def _to_calendars(raw: dict[str, CalendarInput]) -> dict[str, Calendar]:
    out: dict[str, Calendar] = {"WEEKENDS_ONLY": Calendar()}
    for cid, spec in raw.items():
        cs = CalendarSpec(
            calendar_id=cid,
            weekend=spec.weekend,
            valid_until=spec.valid_until,
            holidays=frozenset(spec.holidays),
        )
        out[cid] = Calendar.from_spec(cs)
    return out


def create_app() -> FastAPI:
    app = FastAPI(title="bondpx", version=__version__)
    register_exception_handlers(app)

    @app.middleware("http")
    async def _security_and_request_id(request: Request, call_next: Any) -> Any:
        cfg = load_config()
        raw_req_id = request.headers.get("X-Request-ID", "")
        req_id = raw_req_id if _REQ_ID_RE.match(raw_req_id) else uuid.uuid4().hex[:16]

        # Streamed body size limit
        max_bytes = cfg.max_body_mb * 1024 * 1024
        content_len = request.headers.get("content-length", "")
        declared = int(content_len) if content_len.isdigit() else None
        if declared is not None and declared > max_bytes:
            resp = problem_response(
                status=413,
                title="Payload Too Large",
                detail=f"Body exceeds {cfg.max_body_mb} MB limit",
                code="E_VALIDATION",
            )
            resp.headers["X-Request-ID"] = req_id
            return resp

        body_chunks: list[bytes] = []
        total = 0
        async for chunk in request.stream():
            total += len(chunk)
            if total > max_bytes:
                resp = problem_response(
                    status=413,
                    title="Payload Too Large",
                    detail=f"Body exceeds {cfg.max_body_mb} MB limit",
                    code="E_VALIDATION",
                )
                resp.headers["X-Request-ID"] = req_id
                return resp
            body_chunks.append(chunk)
        request._body = b"".join(body_chunks)

        # Optional API-key auth on /v1/*
        if request.url.path.startswith("/v1/") and cfg.api_key is not None:
            provided = request.headers.get("X-API-Key", "")
            if not hmac.compare_digest(provided.encode("utf-8"), cfg.api_key.encode("utf-8")):
                resp = problem_response(
                    status=401,
                    title="Unauthorized",
                    detail="Invalid or missing X-API-Key",
                    code="E_VALIDATION",
                )
                resp.headers["X-Request-ID"] = req_id
                return resp

        response = await call_next(request)
        response.headers["X-Request-ID"] = req_id
        return response

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/v1/version")
    def version() -> dict[str, Any]:
        import platform

        rust_ver: str | None = None
        backends = ["python"]
        try:
            from bondpx import _core  # type: ignore[attr-defined]

            rust_ver = str(_core.version())
            backends.append("rust")
        except ImportError:
            pass
        return {
            "bondpx": __version__,
            "python": platform.python_version(),
            "rust_core": rust_ver,
            "backends": backends,
        }

    @app.get("/v1/conventions")
    def conventions() -> dict[str, list[Any]]:
        return parse_enum_names()

    @app.post("/v1/schedule")
    def schedule(req: ScheduleRequest) -> dict[str, Any]:
        ts = _to_termsheet(req.termsheet)
        cals = _to_calendars(req.calendars)
        cal = cals.get(ts.calendar, cals["WEEKENDS_ONLY"])
        periods = generate_schedule(ts, cal)
        cfs = build_cashflows(ts, cal, periods)
        return {
            "bond_id": ts.bond_id,
            "periods": [cf.model_dump(mode="json") for cf in cfs],
        }

    @app.post("/v1/price")
    def price(req: PriceRequest) -> dict[str, Any]:
        bond = _prepare(req.termsheet, req.calendars, req.settlement_date)
        if req.yield_value is not None:
            clean, dirty = price_from_yield(
                bond.ts, bond.acc, bond.periods, bond.cfs, req.yield_value
            )
        else:
            assert req.curve is not None  # enforced by PriceRequest validation
            curve = _curve_from(req.curve, req.settlement_date)
            dirty = dirty_price_on_curve(
                remaining_flows(bond.acc, bond.cfs), req.settlement_date, curve, req.z_spread or 0.0
            )
            clean = dirty - bond.acc.accrued_per_100
        return {
            "bond_id": bond.ts.bond_id,
            "settlement_date": req.settlement_date.isoformat(),
            "clean_price": clean,
            "dirty_price": dirty,
            "accrued_interest": bond.acc.accrued_per_100,
            "prev_coupon_date": _iso(bond.acc.prev_coupon_date),
            "next_coupon_date": _iso(bond.acc.next_coupon_date),
            "backend": "python",
        }

    @app.post("/v1/yield")
    def yield_from_price(req: YieldRequest) -> dict[str, Any]:
        bond = _prepare(req.termsheet, req.calendars, req.settlement_date)
        dirty = req.price if req.price_type == "DIRTY" else req.price + bond.acc.accrued_per_100
        sol = solve_yield_detailed(bond.ts, bond.acc, bond.periods, bond.cfs, dirty)
        ytw = yield_to_worst(bond.ts, bond.acc, bond.periods, bond.cfs, dirty, sol.ytm)
        return {
            "bond_id": bond.ts.bond_id,
            "ytm": sol.ytm,
            "ytw": ytw.ytw,
            "ytw_date": ytw.ytw_date.isoformat(),
            "yield_to_calls": [{"date": d.isoformat(), "yield": y} for d, y in ytw.yield_to_calls],
            "iterations": sol.iterations,
            "method": sol.method,
        }

    @app.post("/v1/analytics")
    def analytics(req: PriceRequest) -> dict[str, Any]:
        bond = _prepare(req.termsheet, req.calendars, req.settlement_date)
        ts, acc, periods, cfs = bond.ts, bond.acc, bond.periods, bond.cfs
        h = _BUMP

        if req.yield_value is not None:
            y = req.yield_value
            clean, dirty = price_from_yield(ts, acc, periods, cfs, y)
            p_dn = price_from_yield(ts, acc, periods, cfs, y - h)[1]
            p_up = price_from_yield(ts, acc, periods, cfs, y + h)[1]
        else:
            assert req.curve is not None
            curve = _curve_from(req.curve, req.settlement_date)
            flows = remaining_flows(acc, cfs)
            z = req.z_spread or 0.0
            dirty = dirty_price_on_curve(flows, req.settlement_date, curve, z)
            clean = dirty - acc.accrued_per_100
            y = solve_yield_from_dirty_price(ts, acc, periods, cfs, dirty)
            # Effective measures under a parallel shift of the zero curve.
            p_dn = dirty_price_on_curve(flows, req.settlement_date, curve.shifted(-h), z)
            p_up = dirty_price_on_curve(flows, req.settlement_date, curve.shifted(h), z)

        risk = compute_risk_metrics(ts, acc, periods, cfs, y)
        return {
            "clean_price": clean,
            "dirty_price": dirty,
            "accrued_interest": acc.accrued_per_100,
            "ytm": y,
            "macaulay_duration": risk.macaulay_duration,
            "modified_duration": risk.modified_duration,
            "convexity": risk.convexity,
            "dv01": risk.dv01,
            "yield_elasticity": risk.yield_elasticity,
            "effective_duration": (p_dn - p_up) / (2.0 * h * dirty),
            "effective_convexity": (p_dn + p_up - 2.0 * dirty) / (h * h * dirty),
        }

    @app.post("/v1/spreads")
    def spreads(req: SpreadsRequest) -> dict[str, Any]:
        bond = _prepare(req.termsheet, req.calendars, req.settlement_date)
        curve = _curve_from(req.curve, req.settlement_date)
        dirty = req.price if req.price_type == "DIRTY" else req.price + bond.acc.accrued_per_100
        ytm = solve_yield_from_dirty_price(bond.ts, bond.acc, bond.periods, bond.cfs, dirty)
        s = compute_spreads(
            remaining_flows(bond.acc, bond.cfs),
            req.settlement_date,
            bond.ts.maturity_date,
            curve,
            dirty,
            ytm,
            bond.ts.effective_yield_frequency,
        )
        return {
            "z_spread": s.z_spread,
            "g_spread": None if math.isnan(s.g_spread) else s.g_spread,
            "i_spread": s.i_spread,
            "curve_id": curve.curve_id,
        }

    @app.post("/v1/batch/price")
    def batch_price(
        req: BatchPriceRequest,
        backend: str = Query("auto", pattern="^(auto|rust|python)$"),
    ) -> JSONResponse:
        cfg = load_config()
        chosen = resolve_backend(backend)
        limit = min(_PYTHON_BATCH_CAP, cfg.max_batch) if chosen == "python" else cfg.max_batch
        if len(req.termsheets) > limit:
            return problem_response(
                status=413,
                title="Batch Too Large",
                detail=f"Batch size {len(req.termsheets)} exceeds limit {limit}",
                code="E_VALIDATION",
            )

        t0 = time.perf_counter()
        cals = _to_calendars(req.calendars)
        market = parse_market_snapshot(req.market)
        quotes_by_id, dup_ids = index_quotes(market.quotes)
        curves = build_curves(market, logging.getLogger("bondpx.api"))
        ts_list = [_to_termsheet(t) for t in req.termsheets]
        results = price_portfolio(
            ts_list,
            quotes_by_id,
            cals,
            market.as_of,
            market.settlement_date,
            curves,
            chosen,
        )
        results = [duplicate_quote_error(r) if r.bond_id in dup_ids else r for r in results]
        dur_ms = round((time.perf_counter() - t0) * 1000.0, 3)

        serialized = []
        for r in results:
            d = r.model_dump(mode="json")
            d["status"] = "OK" if r.status == ResultStatus.OK else "ERROR"
            for k, v in list(d.items()):
                if isinstance(v, float) and math.isnan(v):
                    d[k] = None
            serialized.append(d)

        n_ok = sum(1 for r in results if r.status == ResultStatus.OK)
        run_id = hashlib.sha256("|".join(t.bond_id for t in ts_list).encode("utf-8")).hexdigest()[
            :16
        ]
        resp = JSONResponse(
            content={
                "run_id": run_id,
                "n_bonds": len(results),
                "n_ok": n_ok,
                "n_error": len(results) - n_ok,
                "results": serialized,
            }
        )
        resp.headers["Server-Timing"] = f"price;dur={dur_ms}"
        return resp

    @app.post("/v1/curves/bootstrap")
    def bootstrap_curve(req: BootstrapCurveRequest) -> dict[str, Any]:
        spec = to_curve_spec(
            {
                "curve_id": req.curve_id,
                "type": req.type,
                "pillars": req.pillars,
                "interpolation": req.interpolation,
            }
        )
        # Bootstrapping depends only on pillar tenors, not on the calendar date.
        curve, max_err = bootstrap_par_curve(spec, _CURVE_ORIGIN)
        return {
            "curve_id": curve.curve_id,
            "pillars": [
                {"t": t, "zero_rate": z, "discount_factor": curve.df(t)}
                for t, z in zip(curve.times, curve.zeros, strict=True)
            ],
            "max_reprice_error": max_err,
        }

    @app.post("/v1/elasticity/demand")
    def demand_elasticity(req: DemandElasticityRequest) -> dict[str, Any]:
        records = [
            TradeRecord(
                trade_id=str(t["trade_id"]),
                bond_id=str(t["bond_id"]),
                trade_date=date.fromisoformat(str(t["trade_date"])),
                clean_price=float(t["clean_price"]),
                quantity=float(t["quantity"]),
                side=str(t["side"]).upper(),
                rating_bucket=str(t["rating_bucket"]),
                tenor_bucket=str(t["tenor_bucket"]),
            )
            for t in req.trades
        ]
        return {"buckets": estimate_demand_elasticity(records)}

    return app


app = create_app()
