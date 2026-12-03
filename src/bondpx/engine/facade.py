"""Engine facade and end-to-end `run_pipeline` orchestrator (T-503, T-505)."""

from __future__ import annotations

import hashlib
import os
import platform
import time
from collections import Counter
from pathlib import Path

from bondpx.analytics.elasticity import estimate_demand_elasticity
from bondpx.config import load_config
from bondpx.conventions.calendar import Calendar
from bondpx.engine.backend import PythonBatchBackend, RustBatchBackend
from bondpx.errors import ValidationError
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
from bondpx.models.market import Quote
from bondpx.models.results import PricingResult, RunReport
from bondpx.version import __version__


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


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

    quotes_by_id: dict[str, Quote] = {}
    for q in market.quotes:
        if q.bond_id not in quotes_by_id:
            quotes_by_id[q.bond_id] = q

    chosen_backend = backend if backend != "auto" else cfg.backend
    rust_avail = False
    try:
        from bondpx import _core as _rust_check  # type: ignore[attr-defined]

        _ = _rust_check.price_batch
        rust_avail = True
    except (ImportError, AttributeError):
        rust_avail = False

    if chosen_backend == "auto":
        chosen_backend = "rust" if rust_avail else "python"

    py_backend = PythonBatchBackend()
    if chosen_backend == "rust":
        rs_backend = RustBatchBackend()
        rs_idx = [i for i, ts in enumerate(load_res.valid) if not ts.calls]
        py_idx = [i for i, ts in enumerate(load_res.valid) if ts.calls]
        merged: list[PricingResult | None] = [None] * len(load_res.valid)
        if rs_idx:
            rs_ts = [load_res.valid[i] for i in rs_idx]
            rs_res, _ = rs_backend.price_batch(
                rs_ts, quotes_by_id, calendars, market.as_of, market.settlement_date
            )
            for orig_i, r in zip(rs_idx, rs_res, strict=True):
                merged[orig_i] = r
        all_cfs = []
        if py_idx:
            py_ts = [load_res.valid[i] for i in py_idx]
            py_res, py_cfs = py_backend.price_batch(
                py_ts, quotes_by_id, calendars, market.as_of, market.settlement_date
            )
            for orig_i, r in zip(py_idx, py_res, strict=True):
                merged[orig_i] = r.model_copy(
                    update={"warnings": tuple(sorted({*r.warnings, "W_BACKEND_FALLBACK"}))}
                )
            all_cfs.extend(py_cfs)
        valid_results = [r for r in merged if r is not None]
    else:
        valid_results, all_cfs = py_backend.price_batch(
            load_res.valid,
            quotes_by_id,
            calendars,
            market.as_of,
            market.settlement_date,
        )

    err_results = [
        PricingResult(
            bond_id=e.bond_id or f"ROW_{e.row_no}",
            status=ResultStatus.ERROR,
            error_code="E_VALIDATION",
            error_message=f"{e.field}: {e.message}",
            backend="python",
        )
        for e in load_res.errors
    ]
    all_results = valid_results + err_results
    t3 = time.perf_counter()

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
