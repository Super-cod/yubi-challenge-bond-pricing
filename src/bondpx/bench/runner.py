"""Benchmark runner comparing Python vs Rust batch pricing throughput (T-801).

Method: the same Rust-capable rows (no calls, no curve quotes, so both backends do identical
work) are priced by each backend after one warm-up run, `repeat` times. Reported per backend:
mean and sample standard deviation of wall time, a 95% confidence interval for the mean
(Student t), and throughput at the mean. Rust timings include marshalling to numpy and back,
so the speedup is end-to-end, not kernel-only. Single-bond latency percentiles come from the
Python per-bond path (the REST single-bond route).
"""

from __future__ import annotations

import math
import os
import platform
import statistics
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from bondpx.conventions.calendar import Calendar
from bondpx.curves.curve import ZeroCurve
from bondpx.engine.backend import (
    PythonBatchBackend,
    RustBatchBackend,
    needs_python,
    price_one_python,
    rust_available,
)
from bondpx.engine.facade import index_quotes
from bondpx.io.loaders import load_calendars, load_market_snapshot, load_termsheets
from bondpx.models.termsheet import TermSheet

# Two-sided 95% Student-t critical values by degrees of freedom (1..30); normal beyond.
_T95 = (12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228,
        2.201, 2.179, 2.160, 2.145, 2.131, 2.120, 2.110, 2.101, 2.093, 2.086,
        2.080, 2.074, 2.069, 2.064, 2.060, 2.056, 2.052, 2.048, 2.045, 2.042)  # fmt: skip


def _ci95(samples: list[float]) -> tuple[float, float, float]:
    mean = statistics.fmean(samples)
    if len(samples) < 2:
        return mean, 0.0, 0.0
    sd = statistics.stdev(samples)
    df = len(samples) - 1
    t = _T95[df - 1] if df <= len(_T95) else 1.96
    return mean, sd, t * sd / math.sqrt(len(samples))


def _time_runs(fn: Callable[[], object], repeat: int) -> list[float]:
    fn()  # warm-up (imports, caches, rayon pool start-up)
    out: list[float] = []
    for _ in range(repeat):
        t0 = time.perf_counter()
        fn()
        out.append(time.perf_counter() - t0)
    return out


def _summarise(samples: list[float], n: int) -> dict[str, Any]:
    mean, sd, half = _ci95(samples)
    return {
        "mean_ms": round(mean * 1e3, 3),
        "stdev_ms": round(sd * 1e3, 3),
        "ci95_ms": [round((mean - half) * 1e3, 3), round((mean + half) * 1e3, 3)],
        "bonds_per_sec": round(n / mean, 1),
    }


def run_benchmark(data_dir: Path, *, repeat: int = 5, latency_calls: int = 1000) -> dict[str, Any]:
    """Benchmark Python vs Rust batch throughput and Python single-bond latency."""
    cals = {cid: Calendar.from_spec(s) for cid, s in load_calendars(data_dir).items()}
    market = load_market_snapshot(data_dir / "market.json")
    ts_path = data_dir / "termsheets.csv"
    if not ts_path.exists():
        ts_path = data_dir / "termsheets.json"
    load_res = load_termsheets(ts_path, known_calendars=frozenset(cals))
    quotes_by_id, _ = index_quotes(market.quotes)
    rows: list[TermSheet] = [
        t for t in load_res.valid if not needs_python(t, quotes_by_id.get(t.bond_id))
    ]
    n = len(rows)
    no_curves: dict[str, ZeroCurve] = {}

    def run_py() -> object:
        return PythonBatchBackend().price_batch(
            rows, quotes_by_id, cals, market.as_of, market.settlement_date, no_curves
        )

    def run_rs() -> object:
        return RustBatchBackend().price_batch(
            rows, quotes_by_id, cals, market.as_of, market.settlement_date, no_curves
        )

    py = _time_runs(run_py, repeat)
    report: dict[str, Any] = {
        "n_bonds": n,
        "repeat": repeat,
        "python": _summarise(py, n),
        "rust": None,
        "speedup_mean": None,
    }
    if rust_available():
        rs = _time_runs(run_rs, repeat)
        report["rust"] = _summarise(rs, n)
        report["speedup_mean"] = round(statistics.fmean(py) / statistics.fmean(rs), 2)

    # Single-bond latency (Python core), cycling deterministically through the rows.
    lat: list[float] = []
    default_cal = cals.get("WEEKENDS_ONLY", Calendar())
    for i in range(min(latency_calls, 10 * max(n, 1))):
        ts = rows[i % n]
        cal = cals.get(ts.calendar, default_cal)
        q = quotes_by_id.get(ts.bond_id)
        t0 = time.perf_counter()
        price_one_python(ts, q, cal, market.as_of, market.settlement_date)
        lat.append(time.perf_counter() - t0)
    if lat:
        qs = statistics.quantiles(lat, n=100, method="inclusive")
        report["python_single_bond_latency_us"] = {
            "p50": round(qs[49] * 1e6, 1),
            "p95": round(qs[94] * 1e6, 1),
            "p99": round(qs[98] * 1e6, 1),
        }
    report["environment"] = {
        "cpu_count": os.cpu_count() or 1,
        "machine": platform.machine(),
        "processor": platform.processor(),
        "platform": platform.platform(),
        "python": platform.python_version(),
    }
    return report
