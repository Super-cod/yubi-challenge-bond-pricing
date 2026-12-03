"""Curve bootstrap, spreads, yield-to-worst, routing and pipeline-integrity tests."""

from __future__ import annotations

import csv
import json
import math
import re
import shutil
from datetime import date
from pathlib import Path

import pytest

from bondpx.analytics.spreads import (
    compute_spreads,
    dirty_price_on_curve,
    remaining_flows,
    z_spread_from_dirty,
)
from bondpx.conventions.calendar import Calendar
from bondpx.curves.curve import _par_bond_value, bootstrap_par_curve, build_curve
from bondpx.engine.backend import (
    PythonBatchBackend,
    RustBatchBackend,
    needs_python,
    price_one_python,
)
from bondpx.engine.facade import run_pipeline
from bondpx.errors import ValidationError
from bondpx.models.enums import BDC, CurveType, DayCount, QuoteKind, ResultStatus, StubType
from bondpx.models.market import CurvePillar, CurveSpec, Quote
from bondpx.models.termsheet import TermSheet
from bondpx.pricing.accrued import compute_accrued
from bondpx.pricing.callable import yield_to_worst
from bondpx.pricing.cashflows import build_cashflows
from bondpx.pricing.pricer import price_and_derivatives, price_from_yield
from bondpx.pricing.risk import compute_risk_metrics
from bondpx.pricing.solver import solve_yield_from_dirty_price
from bondpx.schedule.generator import generate_schedule

AS_OF = date(2026, 12, 4)
SETTLE = date(2026, 12, 7)
CAL = Calendar()
CALS = {"WEEKENDS_ONLY": CAL}
PAR_SPEC = CurveSpec(
    curve_id="GSEC",
    type=CurveType.PAR_YIELDS,
    pillars=tuple(
        CurvePillar(tenor_years=t, rate=r)
        for t, r in [(0.25, 0.064), (1, 0.066), (3, 0.069), (5, 0.071), (10, 0.0725), (30, 0.0735)]
    ),
)


def _bond(**kw: object) -> TermSheet:
    base: dict[str, object] = {
        "bond_id": "T1",
        "currency": "INR",
        "face_value": 100.0,
        "issue_date": date(2024, 1, 15),
        "maturity_date": date(2034, 1, 15),
        "coupon_rate": 0.08,
        "frequency": 2,
        "day_count": DayCount.ACT_ACT_ICMA,
        "bdc": BDC.UNADJUSTED,
    }
    base.update(kw)
    return TermSheet.model_validate(base)


def _setup(ts: TermSheet, settle: date = SETTLE):  # type: ignore[no-untyped-def]
    periods = generate_schedule(ts, CAL)
    cfs = build_cashflows(ts, CAL, periods)
    return periods, cfs, compute_accrued(ts, settle, CAL, periods, cfs)


# --- curves -------------------------------------------------------------------------------


def test_par_bootstrap_reprices_every_par_pillar() -> None:
    curve, max_err = bootstrap_par_curve(PAR_SPEC, AS_OF)
    assert max_err <= 1e-10
    for t, r in zip(curve.par_times, curve.par_rates, strict=True):
        assert abs(_par_bond_value(curve, t, r) - 1.0) <= 1e-10
        assert curve.par_yield(t) == pytest.approx(r, abs=1e-12)


def test_curve_extrapolates_flat_and_shift_is_parallel() -> None:
    curve = build_curve(PAR_SPEC, AS_OF)
    assert curve.zero(0.01) == curve.zero(curve.times[0])
    assert curve.zero(50.0) == curve.zero(curve.times[-1])
    up = curve.shifted(0.001)
    for t in (0.5, 2.0, 7.0, 20.0):
        assert up.zero(t) - curve.zero(t) == pytest.approx(0.001, abs=1e-15)


# --- spreads ------------------------------------------------------------------------------


def test_z_spread_round_trip() -> None:
    ts = _bond()
    periods, cfs, acc = _setup(ts)
    curve = build_curve(PAR_SPEC, AS_OF)
    flows = remaining_flows(acc, cfs)
    dirty = dirty_price_on_curve(flows, SETTLE, curve, 0.0123)
    assert z_spread_from_dirty(flows, SETTLE, curve, dirty) == pytest.approx(0.0123, abs=1e-10)
    ytm = solve_yield_from_dirty_price(ts, acc, periods, cfs, dirty)
    s = compute_spreads(flows, SETTLE, ts.maturity_date, curve, dirty, ytm, 2)
    assert s.z_spread == pytest.approx(0.0123, abs=1e-10)
    # A bond priced at a positive Z-spread yields above both benchmarks.
    assert s.g_spread > 0.0
    assert s.i_spread > 0.0


def test_z_spread_quote_prices_off_curve_and_reports_spreads() -> None:
    ts = _bond()
    curve = build_curve(PAR_SPEC, AS_OF)
    q = Quote(bond_id="T1", kind=QuoteKind.Z_SPREAD, value=0.015, curve_id="GSEC")
    res, _ = price_one_python(ts, q, CAL, AS_OF, SETTLE, curves={"GSEC": curve})
    assert res.status == ResultStatus.OK
    assert res.z_spread == pytest.approx(0.015, abs=1e-10)
    _, cfs, acc = _setup(ts)
    expected = dirty_price_on_curve(remaining_flows(acc, cfs), SETTLE, curve, 0.015)
    assert res.dirty_price == pytest.approx(expected, abs=1e-12)


def test_unknown_curve_is_a_row_error_not_a_guess() -> None:
    q = Quote(bond_id="T1", kind=QuoteKind.Z_SPREAD, value=0.01, curve_id="NOPE")
    res, _ = price_one_python(_bond(), q, CAL, AS_OF, SETTLE, curves={})
    assert res.status == ResultStatus.ERROR
    assert res.error_code == "E_MARKET_CURVE"


def test_rust_core_rejects_z_spread_quotes() -> None:
    pytest.importorskip("bondpx._core")
    q = Quote(bond_id="T1", kind=QuoteKind.Z_SPREAD, value=0.01, curve_id="GSEC")
    (res,) = RustBatchBackend().price_batch([_bond()], {"T1": q}, CALS, AS_OF, SETTLE, {})
    assert res.error_code == "E_MARKET_CURVE"
    assert needs_python(_bond(), q)


# --- yield to worst -----------------------------------------------------------------------


def test_ytw_equals_ytm_without_calls() -> None:
    ts = _bond()
    periods, cfs, acc = _setup(ts)
    _, dirty = price_from_yield(ts, acc, periods, cfs, 0.07)
    w = yield_to_worst(ts, acc, periods, cfs, dirty, 0.07)
    assert w.ytw == 0.07
    assert w.ytw_date == ts.maturity_date
    assert w.yield_to_calls == ()


def test_premium_bond_called_at_par_has_ytw_below_ytm() -> None:
    call = date(2029, 1, 15)
    ts = _bond(calls=({"date": call, "price": 100.0},))
    periods, cfs, acc = _setup(ts)
    _, dirty = price_from_yield(ts, acc, periods, cfs, 0.06)  # 8% coupon at 6%: premium
    w = yield_to_worst(ts, acc, periods, cfs, dirty, 0.06)
    assert w.ytw < 0.06
    assert w.ytw_date == call
    # Independent check: a bullet maturing on the call date, at the same dirty price.
    short = _bond(maturity_date=call)
    p2, c2, a2 = _setup(short)
    assert w.ytw == pytest.approx(solve_yield_from_dirty_price(short, a2, p2, c2, dirty), abs=1e-10)


def test_discount_bond_ytw_is_ytm() -> None:
    ts = _bond(calls=({"date": date(2029, 1, 15), "price": 100.0},))
    periods, cfs, acc = _setup(ts)
    _, dirty = price_from_yield(ts, acc, periods, cfs, 0.10)  # discount bond: no call is worst
    w = yield_to_worst(ts, acc, periods, cfs, dirty, 0.10)
    assert w.ytw == 0.10
    assert w.ytw_date == ts.maturity_date


def test_imminent_call_far_from_price_still_solves() -> None:
    # Regression: a call weeks away at 101 on a bond trading near 160 has a YTC far below
    # -50%. It used to fail the whole row with "bracket does not straddle zero".
    ts = _bond(coupon_rate=0.1125, maturity_date=date(2045, 1, 15),
               calls=({"date": date(2027, 1, 20), "price": 101.0},))  # fmt: skip
    periods, cfs, acc = _setup(ts)
    _, dirty = price_from_yield(ts, acc, periods, cfs, 0.05)
    w = yield_to_worst(ts, acc, periods, cfs, dirty, 0.05)
    assert w.ytw < -0.5
    assert w.ytw_date == date(2027, 1, 20)


# --- risk and validation ------------------------------------------------------------------


@pytest.mark.parametrize("stub", [StubType.SHORT_FIRST, StubType.LONG_LAST])
def test_modified_duration_is_minus_dp_dy_over_p(stub: StubType) -> None:
    ts = _bond(issue_date=date(2024, 3, 1), stub=stub)
    periods, cfs, acc = _setup(ts)
    y, h = 0.0715, 1e-6
    risk = compute_risk_metrics(ts, acc, periods, cfs, y)
    p0 = price_and_derivatives(ts, acc, periods, cfs, y).dirty_price
    p_dn = price_from_yield(ts, acc, periods, cfs, y - h)[1]
    p_up = price_from_yield(ts, acc, periods, cfs, y + h)[1]
    assert risk.modified_duration == pytest.approx((p_dn - p_up) / (2 * h * p0), rel=1e-7)
    assert risk.convexity == pytest.approx((p_dn + p_up - 2 * p0) / (h * h * p0), rel=1e-3)


def test_pre_issue_settlement_rejected_by_both_backends() -> None:
    ts = _bond(issue_date=date(2027, 3, 1))
    with pytest.raises(ValidationError):
        _setup(ts)
    q = {"T1": Quote(bond_id="T1", kind=QuoteKind.YIELD, value=0.07)}
    backends: list[type[PythonBatchBackend] | type[RustBatchBackend]] = [PythonBatchBackend]
    try:
        import bondpx._core  # noqa: F401

        backends.append(RustBatchBackend)
    except ImportError:
        pass
    for cls in backends:
        (res,) = cls().price_batch([ts], q, CALS, AS_OF, SETTLE, {})
        assert res.error_code == "E_VALIDATION", cls.name


# --- pipeline -----------------------------------------------------------------------------


@pytest.fixture
def small_data(sample_dir: Path, tmp_path: Path) -> Path:
    """First 60 sample bonds plus one invalid row in the middle and one duplicate quote."""
    d = tmp_path / "data"
    d.mkdir()
    for name in ("calendars.json", "trades.csv"):
        if (sample_dir / name).exists():
            shutil.copy(sample_dir / name, d / name)
    with (sample_dir / "termsheets.csv").open(encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        fields = reader.fieldnames
        rows = [r for _, r in zip(range(60), reader, strict=False)]
    bad = dict(rows[0], bond_id="BAD_ROW", coupon_rate="-5")
    rows.insert(30, bad)
    with (d / "termsheets.csv").open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields or [])
        w.writeheader()
        w.writerows(rows)
    market = json.loads((sample_dir / "market.json").read_text(encoding="utf-8"))
    ids = {r["bond_id"] for r in rows}
    market["quotes"] = [q for q in market["quotes"] if q["bond_id"] in ids]
    market["quotes"].append(dict(market["quotes"][0]))  # duplicate quote for the first bond
    (d / "market.json").write_text(json.dumps(market), encoding="utf-8")
    return d


@pytest.mark.parametrize("backend", ["python", "rust"])
def test_pipeline_order_cashflows_and_duplicates(
    small_data: Path, tmp_path: Path, backend: str
) -> None:
    if backend == "rust":
        pytest.importorskip("bondpx._core")
    out = tmp_path / f"out_{backend}"
    report = run_pipeline(small_data, out, backend=backend)

    with (small_data / "termsheets.csv").open(encoding="utf-8", newline="") as fh:
        in_ids = [r["bond_id"] for r in csv.DictReader(fh)]
    with (out / "results.csv").open(encoding="utf-8", newline="") as fh:
        res = list(csv.DictReader(fh))
    assert [r["bond_id"] for r in res] == in_ids  # input order, rejected row included
    by_id = {r["bond_id"]: r for r in res}
    assert by_id["BAD_ROW"]["error_code"] == "E_VALIDATION"
    assert by_id[in_ids[0]]["error_code"] == "E_VALIDATION"  # duplicate quote
    assert report.n_error == 2

    with (out / "cashflows.csv").open(encoding="utf-8", newline="") as fh:
        cf_ids = {r["bond_id"] for r in csv.DictReader(fh)}
    assert set(in_ids) - {"BAD_ROW"} <= cf_ids  # every valid bond, whichever backend priced it


def test_backends_agree_on_whole_pipeline(small_data: Path, tmp_path: Path) -> None:
    pytest.importorskip("bondpx._core")
    run_pipeline(small_data, tmp_path / "py", backend="python")
    run_pipeline(small_data, tmp_path / "rs", backend="rust")
    with (tmp_path / "py" / "results.csv").open(encoding="utf-8", newline="") as fh:
        py = list(csv.DictReader(fh))
    with (tmp_path / "rs" / "results.csv").open(encoding="utf-8", newline="") as fh:
        rs = list(csv.DictReader(fh))
    for a, b in zip(py, rs, strict=True):
        for k in ("status", "error_code", "clean_price", "ytm", "ytw", "z_spread"):
            if a[k] and b[k] and k not in ("status", "error_code"):
                assert math.isclose(float(a[k]), float(b[k]), abs_tol=1e-8), (a["bond_id"], k)
            else:
                assert a[k] == b[k], (a["bond_id"], k)


def test_no_hardcoded_market_levels_in_source() -> None:
    src = Path(__file__).resolve().parents[2] / "src"
    offenders = [
        str(p)
        for p in [*src.rglob("*.py"), *src.rglob("*.rs")]
        if re.search(r"(?<![\d.])0\.068(?!\d)", p.read_text(encoding="utf-8"))
    ]
    assert offenders == []
