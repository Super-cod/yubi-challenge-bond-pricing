"""Engine facade and end-to-end `run_pipeline` orchestrator (T-503, T-505)."""

from __future__ import annotations

import hashlib
import logging
import math
import os
import platform
import time
from collections import Counter
from collections.abc import Iterable
from pathlib import Path

from bondpx.analytics.elasticity import estimate_demand_elasticity
from bondpx.config import load_config
from bondpx.conventions.calendar import Calendar
from bondpx.curves.curve import ZeroCurve, build_curve
from bondpx.engine.backend import (
    PythonBatchBackend,
    build_cashflow_table,
    price_portfolio,
    resolve_backend,
)
from bondpx.errors import BondPxError, ValidationError
from bondpx.io.loaders import (
    load_calendars,
    load_market_snapshot,
    load_termsheets,
    load_trades,
)
from bondpx.io.writers import (
    write_cashflows_csv,
    write_elasticity_json,
    write_results_csv,
    write_run_report_json,
)
from bondpx.logging_config import configure_logging
from bondpx.models.enums import ResultStatus
from bondpx.models.market import MarketSnapshot, Quote
from bondpx.models.results import PricingResult, RunReport
from bondpx.models.termsheet import TermSheet
from bondpx.version import __version__


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


_PARITY_SAMPLE = 200
_PARITY_TOL = 1e-8


class ParityError(BondPxError):
    """Rust and Python backends disagreed on the self-parity sample."""

    code = "E_INTERNAL"


def index_quotes(quotes: Iterable[Quote]) -> tuple[dict[str, Quote], frozenset[str]]:
    """Index quotes by bond; bonds with more than one quote are reported, not silently picked."""
    by_id: dict[str, Quote] = {}
    dups: set[str] = set()
    for q in quotes:
        if q.bond_id in by_id:
            dups.add(q.bond_id)
        else:
            by_id[q.bond_id] = q
    return by_id, frozenset(dups)


def duplicate_quote_error(r: PricingResult) -> PricingResult:
    return PricingResult(
        bond_id=r.bond_id,
        status=ResultStatus.ERROR,
        error_code="E_VALIDATION",
        error_message="More than one quote supplied for this bond_id",
        backend=r.backend,
    )


def build_curves(market: MarketSnapshot, logger: logging.Logger) -> dict[str, ZeroCurve]:
    """Build every market curve. A curve that fails to build is left out (and logged);
    bonds quoting it then fail with E_MARKET_CURVE instead of the whole run failing."""
    curves: dict[str, ZeroCurve] = {}
    for spec in market.curves:
        try:
            curves[spec.curve_id] = build_curve(spec, market.as_of)
        except BondPxError as exc:
            logger.warning(
                "Curve build failed",
                extra={"curve_id": spec.curve_id, "error": exc.message},
            )
    return curves


def _self_parity_check(
    termsheets: list[TermSheet],
    results: list[PricingResult],
    quotes_by_id: dict[str, Quote],
    calendars: dict[str, Calendar],
    market: MarketSnapshot,
    curves: dict[str, ZeroCurve],
) -> None:
    rust_rows = sorted(
        (i for i, r in enumerate(results) if r.backend == "rust"),
        key=lambda i: termsheets[i].bond_id,
    )[:_PARITY_SAMPLE]
    if not rust_rows:
        return
    py_res = PythonBatchBackend().price_batch(
        [termsheets[i] for i in rust_rows],
        quotes_by_id,
        calendars,
        market.as_of,
        market.settlement_date,
        curves,
    )
    fields = ("clean_price", "dirty_price", "accrued_interest", "ytm", "modified_duration")
    for i, p in zip(rust_rows, py_res, strict=True):
        r = results[i]
        if r.status != p.status or r.error_code != p.error_code:
            raise ParityError(f"Self-parity status mismatch for {r.bond_id}")
        for name in fields:
            a, b = getattr(r, name), getattr(p, name)
            if (math.isnan(a) != math.isnan(b)) or abs(a - b) > _PARITY_TOL:
                raise ParityError(f"Self-parity mismatch for {r.bond_id}.{name}: {a} vs {b}")


def run_pipeline(
    data_dir: Path,
    out_dir: Path,
    *,
    backend: str = "auto",
) -> RunReport:
    """Execute the end-to-end batch pricing pipeline on `data_dir` -> `out_dir`."""
    cfg = load_config()
    logger = configure_logging(cfg.log_level)

    t0 = time.perf_counter()
    ts_path = data_dir / "termsheets.csv"
    if not ts_path.exists():
        ts_path = data_dir / "termsheets.json"
    if not ts_path.exists():
        raise ValidationError(f"No termsheets.csv or termsheets.json found in {data_dir}")
    if not (data_dir / "market.json").exists():
        raise ValidationError(f"No market.json found in {data_dir}")

    cal_specs = load_calendars(data_dir, max_input_mb=cfg.max_input_mb)
    calendars = {cid: Calendar.from_spec(spec) for cid, spec in cal_specs.items()}
    market = load_market_snapshot(data_dir / "market.json", max_input_mb=cfg.max_input_mb)
    trades = load_trades(data_dir / "trades.csv", max_input_mb=cfg.max_input_mb)
    t1 = time.perf_counter()

    load_res = load_termsheets(
        ts_path,
        known_calendars=frozenset(calendars.keys()),
        max_input_mb=cfg.max_input_mb,
    )
    t2 = time.perf_counter()

    input_sha = _sha256_file(ts_path)
    run_id = input_sha[:16]

    quotes_by_id, dup_quote_ids = index_quotes(market.quotes)
    curves = build_curves(market, logger)

    chosen_backend = resolve_backend(backend if backend != "auto" else cfg.backend)
    valid_results = price_portfolio(
        load_res.valid,
        quotes_by_id,
        calendars,
        market.as_of,
        market.settlement_date,
        curves,
        chosen_backend,
    )

    # Self-parity check (T-505): re-price a deterministic sample of Rust-priced rows with the
    # Python reference core and fail the run if the backends disagree.
    if chosen_backend == "rust":
        _self_parity_check(load_res.valid, valid_results, quotes_by_id, calendars, market, curves)

    valid_results = [
        duplicate_quote_error(r) if r.bond_id in dup_quote_ids else r for r in valid_results
    ]

    # Results (valid and rejected rows) in original input-row order.
    keyed: list[tuple[int, PricingResult]] = list(
        zip(load_res.valid_rows, valid_results, strict=True)
    )
    keyed += [
        (
            e.row_no,
            PricingResult(
                bond_id=e.bond_id or f"ROW_{e.row_no}",
                status=ResultStatus.ERROR,
                error_code="E_VALIDATION",
                error_message=f"{e.field}: {e.message}",
                backend="python",
            ),
        )
        for e in load_res.errors
    ]
    keyed.sort(key=lambda kv: kv[0])
    all_results = [r for _, r in keyed]
    t3 = time.perf_counter()
    all_cfs = build_cashflow_table(load_res.valid, calendars)

    out_dir.mkdir(parents=True, exist_ok=True)
    results_path = out_dir / "results.csv"
    cashflows_path = out_dir / "cashflows.csv"
    elasticity_path = out_dir / "elasticity.json"
    report_path = out_dir / "run_report.json"

    write_results_csv(results_path, all_results)
    write_cashflows_csv(cashflows_path, all_cfs)
    elasticity_entries = estimate_demand_elasticity(trades)
    write_elasticity_json(elasticity_path, elasticity_entries)
    t4 = time.perf_counter()

    output_sha = _sha256_file(results_path)
    err_counts = Counter(
        r.error_code for r in all_results if r.status == ResultStatus.ERROR and r.error_code
    )
    n_ok = sum(1 for r in all_results if r.status == ResultStatus.OK)
    n_err = len(all_results) - n_ok
    price_s = max(t3 - t2, 1e-9)

    rust_ver = "unavailable"
    try:
        from bondpx import _core  # type: ignore[attr-defined]

        rust_ver = str(_core.version())
    except ImportError:
        pass

    report = RunReport(
        run_id=run_id,
        input_sha256=input_sha,
        output_sha256=output_sha,
        backend=chosen_backend,
        n_bonds=len(all_results),
        n_ok=n_ok,
        n_error=n_err,
        error_counts_by_code=dict(sorted(err_counts.items())),
        timings_ms={
            "load_ms": round((t1 - t0) * 1000.0, 3),
            "validate_ms": round((t2 - t1) * 1000.0, 3),
            "price_ms": round((t3 - t2) * 1000.0, 3),
            "write_ms": round((t4 - t3) * 1000.0, 3),
        },
        throughput_bonds_per_sec=round(len(all_results) / price_s, 2),
        versions={"bondpx": __version__, "bondpx_core": rust_ver},
        environment={
            "cpu_count": os.cpu_count() or 1,
            "python": platform.python_version(),
            "platform": platform.platform(),
        },
    )
    write_run_report_json(report_path, report)
    logger.info(
        "Completed bondpx run",
        extra={"run_id": run_id, "backend": chosen_backend, "status": "OK"},
    )
    return report
