"""Python <-> Rust parity tests across sample dataset and edge cases (T-704)."""

from __future__ import annotations

import math
from pathlib import Path

import pytest

from bondpx.conventions.calendar import Calendar
from bondpx.engine.backend import PythonBatchBackend, RustBatchBackend, needs_python
from bondpx.engine.facade import index_quotes
from bondpx.io.loaders import load_calendars, load_market_snapshot, load_termsheets
from bondpx.models.enums import ResultStatus


@pytest.mark.parity
def test_python_rust_parity_on_sample(sample_dir: Path, rust_core: object) -> None:
    _ = rust_core  # ensures BONDPX_REQUIRE_RUST=1 enforces availability
    cal_specs = load_calendars(sample_dir)
    cals = {cid: Calendar.from_spec(s) for cid, s in cal_specs.items()}
    market = load_market_snapshot(sample_dir / "market.json")
    load_res = load_termsheets(
        sample_dir / "termsheets.csv",
        known_calendars=frozenset(cals.keys()),
    )
    quotes_by_id, _ = index_quotes(market.quotes)
    # Every row the router would send to Rust (no calls, no curve-quoted rows).
    ts_list = [t for t in load_res.valid if not needs_python(t, quotes_by_id.get(t.bond_id))]
    assert len(ts_list) > 500

    py_res = PythonBatchBackend().price_batch(
        ts_list, quotes_by_id, cals, market.as_of, market.settlement_date, {}
    )
    rs_res = RustBatchBackend().price_batch(
        ts_list, quotes_by_id, cals, market.as_of, market.settlement_date, {}
    )

    assert len(py_res) == len(rs_res)
    for p, r in zip(py_res, rs_res, strict=True):
        assert p.bond_id == r.bond_id
        assert p.status == r.status
        assert p.settlement_date == r.settlement_date
        assert p.next_coupon_date == r.next_coupon_date
        assert p.prev_coupon_date == r.prev_coupon_date
        if p.status == ResultStatus.OK:
            assert r.clean_price == pytest.approx(p.clean_price, abs=1e-9)
            assert r.dirty_price == pytest.approx(p.dirty_price, abs=1e-9)
            assert r.accrued_interest == pytest.approx(p.accrued_interest, abs=1e-9)
            assert r.ytm == pytest.approx(p.ytm, abs=1e-9)
            assert r.macaulay_duration == pytest.approx(p.macaulay_duration, abs=1e-9)
            assert r.modified_duration == pytest.approx(p.modified_duration, abs=1e-9)
            assert r.dv01 == pytest.approx(p.dv01, abs=1e-9)
            assert r.convexity == pytest.approx(p.convexity, rel=1e-9, abs=1e-9)
        else:
            assert math.isnan(r.clean_price)
