"""Benchmark runner comparing Python vs Rust batch pricing throughput (T-801)."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from bondpx.conventions.calendar import Calendar
from bondpx.engine.backend import PythonBatchBackend, RustBatchBackend
from bondpx.io.loaders import load_calendars, load_market_snapshot, load_termsheets
from bondpx.models.market import Quote


def run_benchmark(data_dir: Path) -> dict[str, Any]:
    """Benchmark Python vs Rust batch throughput on `data_dir`."""
    cal_specs = load_calendars(data_dir)
    cals = {cid: Calendar.from_spec(s) for cid, s in cal_specs.items()}
    market = load_market_snapshot(data_dir / "market.json")
    load_res = load_termsheets(
        data_dir / "termsheets.csv",
        known_calendars=frozenset(cals.keys()),
    )
    ts_list = [t for t in load_res.valid if not t.calls]
    quotes_by_id: dict[str, Quote] = {q.bond_id: q for q in market.quotes}

    t0 = time.perf_counter()
    PythonBatchBackend().price_batch(
        ts_list, quotes_by_id, cals, market.as_of, market.settlement_date
    )
    py_s = max(time.perf_counter() - t0, 1e-9)

    rust_s: float | None = None
    try:
        t1 = time.perf_counter()
        RustBatchBackend().price_batch(
            ts_list, quotes_by_id, cals, market.as_of, market.settlement_date
        )
        rust_s = max(time.perf_counter() - t1, 1e-9)
    except Exception:
        rust_s = None

    n = len(ts_list)
    return {
        "n_bonds": n,
        "python_ms": round(py_s * 1000.0, 2),
        "python_bonds_per_sec": round(n / py_s, 1),
        "rust_ms": round(rust_s * 1000.0, 2) if rust_s is not None else None,
        "rust_bonds_per_sec": round(n / rust_s, 1) if rust_s is not None else None,
        "speedup": round(py_s / rust_s, 2) if rust_s is not None else None,
    }
