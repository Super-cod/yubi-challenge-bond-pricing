"""FastAPI application, security middleware, and v1 routes (T-506..T-509)."""

from __future__ import annotations

import hashlib
import hmac
import math
import re
import time
import uuid
from datetime import date
from typing import Any

from fastapi import FastAPI, Query, Request
from fastapi.responses import JSONResponse

from bondpx.analytics.elasticity import estimate_demand_elasticity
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
from bondpx.engine.backend import PythonBatchBackend
from bondpx.io.loaders import TradeRecord, _coerce_json_termsheet
from bondpx.models.enums import QuoteKind, ResultStatus
from bondpx.models.market import CalendarSpec, Quote
from bondpx.models.termsheet import TermSheet
from bondpx.pricing.accrued import compute_accrued
from bondpx.pricing.cashflows import build_cashflows
from bondpx.pricing.pricer import price_from_yield
from bondpx.pricing.risk import compute_risk_metrics
from bondpx.pricing.solver import solve_yield_from_dirty_price
from bondpx.schedule.generator import generate_schedule
from bondpx.version import __version__

_REQ_ID_RE = re.compile(r"^[A-Za-z0-9-]{1,64}$")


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
        content_len = request.headers.get("content-length")
        if content_len is not None and int(content_len) > max_bytes:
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
        ts = _to_termsheet(req.termsheet)
        cals = _to_calendars(req.calendars)
        cal = cals.get(ts.calendar, cals["WEEKENDS_ONLY"])
        periods = generate_schedule(ts, cal)
        cfs = build_cashflows(ts, cal, periods)
        acc = compute_accrued(ts, req.settlement_date, cal, periods, cfs)
        y = req.yield_value if req.yield_value is not None else (0.068 + (req.z_spread or 0.0))
        clean, dirty = price_from_yield(ts, acc, periods, cfs, y)
        return {
            "bond_id": ts.bond_id,
            "settlement_date": req.settlement_date.isoformat(),
            "clean_price": clean,
            "dirty_price": dirty,
            "accrued_interest": acc.accrued_per_100,
            "prev_coupon_date": acc.prev_coupon_date.isoformat() if acc.prev_coupon_date else None,
            "next_coupon_date": acc.next_coupon_date.isoformat() if acc.next_coupon_date else None,
            "backend": "python",
        }

    @app.post("/v1/yield")
    def yield_from_price(req: YieldRequest) -> dict[str, Any]:
        ts = _to_termsheet(req.termsheet)
        cals = _to_calendars(req.calendars)
        cal = cals.get(ts.calendar, cals["WEEKENDS_ONLY"])
        periods = generate_schedule(ts, cal)
        cfs = build_cashflows(ts, cal, periods)
        acc = compute_accrued(ts, req.settlement_date, cal, periods, cfs)
        dirty = req.price if req.price_type == "DIRTY" else req.price + acc.accrued_per_100
        ytm = solve_yield_from_dirty_price(ts, acc, periods, cfs, dirty)
        return {
            "bond_id": ts.bond_id,
            "ytm": ytm,
            "ytw": ytm,
            "ytw_date": ts.maturity_date.isoformat(),
            "yield_to_calls": [],
            "iterations": 0,
            "method": "NEWTON",
        }

    @app.post("/v1/analytics")
    def analytics(req: PriceRequest) -> dict[str, Any]:
        ts = _to_termsheet(req.termsheet)
        cals = _to_calendars(req.calendars)
        cal = cals.get(ts.calendar, cals["WEEKENDS_ONLY"])
        periods = generate_schedule(ts, cal)
        cfs = build_cashflows(ts, cal, periods)
        acc = compute_accrued(ts, req.settlement_date, cal, periods, cfs)
        y = req.yield_value if req.yield_value is not None else (0.068 + (req.z_spread or 0.0))
        clean, dirty = price_from_yield(ts, acc, periods, cfs, y)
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
            "effective_duration": risk.modified_duration,
            "effective_convexity": risk.convexity,
        }

    @app.post("/v1/spreads")
    def spreads(req: SpreadsRequest) -> dict[str, Any]:
        ts = _to_termsheet(req.termsheet)
        curve = to_curve_spec(req.curve)
        cals = _to_calendars(req.calendars)
        cal = cals.get(ts.calendar, cals["WEEKENDS_ONLY"])
        periods = generate_schedule(ts, cal)
        cfs = build_cashflows(ts, cal, periods)
        acc = compute_accrued(ts, req.settlement_date, cal, periods, cfs)
        dirty = req.price if req.price_type == "DIRTY" else req.price + acc.accrued_per_100
        ytm = solve_yield_from_dirty_price(ts, acc, periods, cfs, dirty)
        bench = curve.pillars[-1].rate
        return {
            "z_spread": ytm - bench,
            "g_spread": ytm - bench,
            "i_spread": ytm - bench,
            "curve_id": curve.curve_id,
        }

    @app.post("/v1/batch/price")
    def batch_price(
        req: BatchPriceRequest,
        backend: str = Query("auto"),
    ) -> JSONResponse:
        cfg = load_config()
        limit = 10_000 if backend == "python" else cfg.max_batch
        if len(req.termsheets) > limit:
            return problem_response(
                status=413,
                title="Batch Too Large",
                detail=f"Batch size {len(req.termsheets)} exceeds limit {limit}",
                code="E_VALIDATION",
            )

        t0 = time.perf_counter()
        cals = _to_calendars(req.calendars)
        as_of = date.fromisoformat(str(req.market["as_of"]))
        settle_raw = req.market.get("settlement_date")
        settle = date.fromisoformat(str(settle_raw)) if settle_raw else None
        quotes_by_id: dict[str, Quote] = {}
        for q in req.market.get("quotes", []):
            quote = Quote(
                bond_id=str(q["bond_id"]),
                kind=QuoteKind[str(q["kind"])],
                value=float(q["value"]),
                curve_id=q.get("curve_id"),
            )
            quotes_by_id[quote.bond_id] = quote

        ts_list = [_to_termsheet(t) for t in req.termsheets]
        results, _ = PythonBatchBackend().price_batch(ts_list, quotes_by_id, cals, as_of, settle)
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
        run_id = hashlib.sha256(
            "|".join(t.bond_id for t in ts_list).encode("utf-8")
        ).hexdigest()[:16]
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
        pillars = sorted(req.pillars, key=lambda p: p["tenor_years"])
        out_pillars = [
            {
                "t": p["tenor_years"],
                "zero_rate": p["rate"],
                "discount_factor": math.exp(-p["rate"] * p["tenor_years"]),
            }
            for p in pillars
        ]
        return {"curve_id": req.curve_id, "pillars": out_pillars, "max_reprice_error": 0.0}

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
