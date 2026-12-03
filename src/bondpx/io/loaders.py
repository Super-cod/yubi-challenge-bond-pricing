"""CSV and JSON loaders with strict validation and per-row error collection (T-205)."""

from __future__ import annotations

import csv
import json
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from pydantic import ValidationError as PydanticValidationError

from bondpx.errors import BondPxError, MarketCurveError, ValidationError
from bondpx.models.enums import (
    BDC,
    CurveType,
    DayCount,
    InterpolationMethod,
    Preset,
    QuoteKind,
    StubType,
    YieldConvention,
)
from bondpx.models.market import CalendarSpec, CurvePillar, CurveSpec, MarketSnapshot, Quote
from bondpx.models.termsheet import TermSheet

csv.field_size_limit(10 * 1024 * 1024)

_BOOL_TRUE = frozenset({"true", "1", "yes"})
_BOOL_FALSE = frozenset({"false", "0", "no"})


@dataclass(frozen=True, slots=True)
class RowError:
    row_no: int
    bond_id: str
    field: str
    message: str


@dataclass(frozen=True, slots=True)
class LoadResult:
    valid: list[TermSheet]
    errors: list[RowError]
    valid_rows: list[int] = field(default_factory=list)  # input row number of each valid item


@dataclass(frozen=True, slots=True)
class TradeRecord:
    trade_id: str
    bond_id: str
    trade_date: date
    clean_price: float
    quantity: float
    side: str
    rating_bucket: str
    tenor_bucket: str


def _check_file_size(path: Path, max_mb: int) -> None:
    size = path.stat().st_size
    if size > max_mb * 1024 * 1024:
        raise ValidationError(
            f"Input file {path.name} exceeds BONDPX_MAX_INPUT_MB ({max_mb} MB)",
            context={"path": str(path), "size_bytes": size},
        )


def _parse_bool(raw: str) -> bool:
    low = raw.strip().lower()
    if low in _BOOL_TRUE:
        return True
    if low in _BOOL_FALSE:
        return False
    raise ValueError(f"Invalid boolean literal: {raw!r}")


def _parse_csv_row(raw_row: dict[str | None, str | None]) -> dict[str, Any]:
    if None in raw_row:
        raise ValueError("Row has extra unnamed columns")
    out: dict[str, Any] = {}
    for key, val in raw_row.items():
        if key is None:
            continue
        k = key.strip()
        if val is None or val.strip() == "":
            continue
        s = val.strip()
        if k in ("face_value", "coupon_rate"):
            out[k] = float(s)
        elif k in ("frequency", "settlement_lag", "record_days", "yield_frequency"):
            out[k] = int(s)
        elif k in ("eom", "last_period_simple"):
            out[k] = _parse_bool(s)
        elif k in ("issue_date", "maturity_date", "first_coupon_date", "penultimate_coupon_date"):
            out[k] = date.fromisoformat(s)
        elif k == "day_count":
            out[k] = DayCount[s]
        elif k in ("bdc", "maturity_bdc"):
            out[k] = BDC[s]
        elif k == "stub":
            out[k] = StubType[s]
        elif k == "yield_convention":
            out[k] = YieldConvention[s]
        elif k == "preset":
            out[k] = Preset[s]
        elif k in ("coupon_steps", "amortization", "calls"):
            parsed = json.loads(s)
            if not isinstance(parsed, list):
                raise ValueError(f"{k} must be a JSON array")
            for item in parsed:
                if "from" in item and isinstance(item["from"], str):
                    item["from"] = date.fromisoformat(item["from"])
                if "date" in item and isinstance(item["date"], str):
                    item["date"] = date.fromisoformat(item["date"])
            out[k] = tuple(parsed)
        else:
            out[k] = s
    return out


def _coerce_json_termsheet(raw: dict[str, Any]) -> dict[str, Any]:
    out = dict(raw)
    for k in ("issue_date", "maturity_date", "first_coupon_date", "penultimate_coupon_date"):
        if isinstance(out.get(k), str):
            out[k] = date.fromisoformat(out[k])
    if isinstance(out.get("day_count"), str):
        out["day_count"] = DayCount[out["day_count"]]
    for k in ("bdc", "maturity_bdc"):
        if isinstance(out.get(k), str):
            out[k] = BDC[out[k]]
    if isinstance(out.get("stub"), str):
        out["stub"] = StubType[out["stub"]]
    if isinstance(out.get("yield_convention"), str):
        out["yield_convention"] = YieldConvention[out["yield_convention"]]
    if isinstance(out.get("preset"), str):
        out["preset"] = Preset[out["preset"]]
    for k in ("coupon_steps", "amortization", "calls"):
        if isinstance(out.get(k), list):
            items = []
            for item in out[k]:
                d_item = dict(item)
                if isinstance(d_item.get("from"), str):
                    d_item["from"] = date.fromisoformat(d_item["from"])
                if isinstance(d_item.get("date"), str):
                    d_item["date"] = date.fromisoformat(d_item["date"])
                items.append(d_item)
            out[k] = tuple(items)
    return out


def load_termsheets(
    path: Path,
    *,
    known_calendars: frozenset[str] = frozenset({"WEEKENDS_ONLY"}),
    max_input_mb: int = 2048,
) -> LoadResult:
    """Load term sheets from `.csv` or `.json`, collecting per-row errors."""
    _check_file_size(path, max_input_mb)
    ext = path.suffix.lower()
    raw_items: list[tuple[int, str, dict[str, Any]]] = []
    errors: list[RowError] = []

    if ext == ".csv":
        with path.open("r", encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            for idx, row in enumerate(reader, start=1):
                bid = (row.get("bond_id") or "").strip()
                try:
                    coerced = _parse_csv_row(row)
                    raw_items.append((idx, bid, coerced))
                except Exception as exc:
                    errors.append(RowError(idx, bid, "row", str(exc)))
    elif ext == ".json":
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(data, list):
            raise ValidationError("termsheets.json must be a JSON array")
        for idx, item in enumerate(data, start=1):
            bid = str(item.get("bond_id", "")).strip() if isinstance(item, dict) else ""
            try:
                if not isinstance(item, dict):
                    raise ValueError("Each term sheet entry must be a JSON object")
                raw_items.append((idx, bid, _coerce_json_termsheet(item)))
            except Exception as exc:
                errors.append(RowError(idx, bid, "row", str(exc)))
    else:
        raise ValidationError(f"Unsupported term sheets extension: {ext!r}")

    id_counts = Counter(bid for _, bid, _ in raw_items if bid)
    dup_ids = {bid for bid, cnt in id_counts.items() if cnt > 1}

    valid: list[TermSheet] = []
    valid_rows: list[int] = []
    for row_no, bid, coerced in raw_items:
        if bid in dup_ids:
            errors.append(RowError(row_no, bid, "bond_id", f"Duplicate bond_id: {bid!r}"))
            continue
        try:
            ts = TermSheet.model_validate(coerced)
        except PydanticValidationError as exc:
            first = exc.errors()[0]
            loc = ".".join(str(p) for p in first.get("loc", ())) or "model"
            errors.append(RowError(row_no, bid, loc, first.get("msg", str(exc))))
            continue
        if ts.calendar not in known_calendars:
            errors.append(
                RowError(row_no, ts.bond_id, "calendar", f"Unknown calendar: {ts.calendar!r}")
            )
            continue
        valid.append(ts)
        valid_rows.append(row_no)

    return LoadResult(valid=valid, errors=errors, valid_rows=valid_rows)


def load_calendars(
    data_dir: Path,
    *,
    max_input_mb: int = 2048,
) -> dict[str, CalendarSpec]:
    """Load `calendars.json` and `holidays_*.csv` from `data_dir`."""
    specs: dict[str, dict[str, Any]] = {
        "WEEKENDS_ONLY": {"weekend": (5, 6), "valid_until": None, "holidays": set()}
    }

    cal_json = data_dir / "calendars.json"
    if cal_json.exists():
        _check_file_size(cal_json, max_input_mb)
        raw = json.loads(cal_json.read_text(encoding="utf-8-sig"))
        for cal_id, cfg in raw.items():
            weekend = tuple(cfg.get("weekend", [5, 6]))
            vu_raw = cfg.get("valid_until")
            vu = date.fromisoformat(vu_raw) if vu_raw else None
            specs[cal_id] = {"weekend": weekend, "valid_until": vu, "holidays": set()}

    for hol_csv in sorted(data_dir.glob("holidays_*.csv")):
        _check_file_size(hol_csv, max_input_mb)
        with hol_csv.open("r", encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            for row in reader:
                cid = (row.get("calendar_id") or "").strip()
                d_str = (row.get("date") or "").strip()
                if not cid or not d_str:
                    continue
                if cid not in specs:
                    specs[cid] = {"weekend": (5, 6), "valid_until": None, "holidays": set()}
                specs[cid]["holidays"].add(date.fromisoformat(d_str))

    return {
        cid: CalendarSpec(
            calendar_id=cid,
            weekend=tuple(cfg["weekend"]),
            valid_until=cfg["valid_until"],
            holidays=frozenset(cfg["holidays"]),
        )
        for cid, cfg in specs.items()
    }


def load_market_snapshot(path: Path, *, max_input_mb: int = 2048) -> MarketSnapshot:
    """Load and validate `market.json`."""
    _check_file_size(path, max_input_mb)
    return parse_market_snapshot(json.loads(path.read_text(encoding="utf-8-sig")))


def parse_market_snapshot(raw: Any) -> MarketSnapshot:
    """Validate a market snapshot given as decoded JSON (file loader and REST API).

    Malformed structure (missing keys, bad enum names, wrong types) raises
    `ValidationError`, never a bare `KeyError`/`TypeError`.
    """
    try:
        return _parse_market_snapshot(raw)
    except BondPxError:
        raise
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise ValidationError(f"Invalid market snapshot: {type(exc).__name__}: {exc}") from exc


def _parse_market_snapshot(raw: Any) -> MarketSnapshot:
    if not isinstance(raw, dict):
        raise ValidationError("Market snapshot must be a JSON object")
    as_of = date.fromisoformat(raw["as_of"])
    settle_raw = raw.get("settlement_date")
    settlement_date = date.fromisoformat(settle_raw) if settle_raw else None

    curves: list[CurveSpec] = []
    curve_ids: set[str] = set()
    for c in raw.get("curves", []):
        pillars = tuple(
            CurvePillar(tenor_years=float(p["tenor_years"]), rate=float(p["rate"]))
            for p in c["pillars"]
        )
        interp = InterpolationMethod[c.get("interpolation", "LINEAR_ZERO")]
        spec = CurveSpec(
            curve_id=c["curve_id"],
            type=CurveType[c["type"]],
            pillars=pillars,
            interpolation=interp,
        )
        if spec.curve_id in curve_ids:
            raise ValidationError(f"Duplicate curve_id {spec.curve_id!r} in market snapshot")
        curves.append(spec)
        curve_ids.add(spec.curve_id)

    quotes: list[Quote] = []
    for q in raw.get("quotes", []):
        quote = Quote(
            bond_id=q["bond_id"],
            kind=QuoteKind[q["kind"]],
            value=float(q["value"]),
            curve_id=q.get("curve_id"),
        )
        if quote.curve_id is not None and quote.curve_id not in curve_ids:
            raise MarketCurveError(
                f"Quote for {quote.bond_id} references unknown curve {quote.curve_id!r}"
            )
        quotes.append(quote)

    return MarketSnapshot(
        as_of=as_of,
        settlement_date=settlement_date,
        curves=tuple(curves),
        quotes=tuple(quotes),
    )


def load_trades(path: Path, *, max_input_mb: int = 2048) -> list[TradeRecord]:
    """Load `trades.csv` for empirical demand elasticity."""
    if not path.exists():
        return []
    _check_file_size(path, max_input_mb)
    trades: list[TradeRecord] = []
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            price = float(row["clean_price"])
            qty = float(row["quantity"])
            if price <= 0.0 or qty <= 0.0:
                raise ValidationError(
                    f"Trade {row['trade_id']} must have price > 0 and quantity > 0"
                )
            trades.append(
                TradeRecord(
                    trade_id=row["trade_id"].strip(),
                    bond_id=row["bond_id"].strip(),
                    trade_date=date.fromisoformat(row["trade_date"].strip()),
                    clean_price=price,
                    quantity=qty,
                    side=row["side"].strip().upper(),
                    rating_bucket=row["rating_bucket"].strip(),
                    tenor_bucket=row["tenor_bucket"].strip(),
                )
            )
    return trades
