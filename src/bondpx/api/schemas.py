"""Pydantic v2 request/response schemas for the REST API (T-507, T-508)."""

from __future__ import annotations

from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from bondpx.models.enums import BDC, CurveType, DayCount, InterpolationMethod, QuoteKind, StubType
from bondpx.models.market import CurvePillar, CurveSpec
from bondpx.models.termsheet import FiniteFloat


class _ApiModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CalendarInput(_ApiModel):
    weekend: tuple[int, ...] = (5, 6)
    holidays: tuple[date, ...] = ()
    valid_until: date | None = None


class TermSheetInput(_ApiModel):
    bond_id: str = Field(min_length=1, max_length=64)
    isin: str | None = Field(default=None, min_length=12, max_length=12)
    currency: str = Field(min_length=3, max_length=3)
    face_value: FiniteFloat = Field(gt=0.0, le=1e12)
    issue_date: date
    maturity_date: date
    coupon_rate: FiniteFloat = Field(ge=0.0, le=1.0)
    frequency: int
    day_count: str | None = None
    bdc: str | None = None
    maturity_bdc: str | None = None
    calendar: str = "WEEKENDS_ONLY"
    eom: bool = False
    stub: str = "SHORT_FIRST"
    first_coupon_date: date | None = None
    penultimate_coupon_date: date | None = None
    settlement_lag: int = Field(default=1, ge=0, le=30)
    record_days: int = Field(default=0, ge=0, le=60)
    coupon_steps: list[dict[str, Any]] = Field(default_factory=list, max_length=600)
    amortization: list[dict[str, Any]] = Field(default_factory=list, max_length=600)
    calls: list[dict[str, Any]] = Field(default_factory=list, max_length=600)
    yield_convention: str | None = None
    yield_frequency: int | None = None
    last_period_simple: bool = False
    preset: str = "NONE"


class ScheduleRequest(_ApiModel):
    termsheet: TermSheetInput
    calendars: dict[str, CalendarInput] = Field(default_factory=dict)


class PriceRequest(_ApiModel):
    termsheet: TermSheetInput
    settlement_date: date
    calendars: dict[str, CalendarInput] = Field(default_factory=dict)
    yield_value: FiniteFloat | None = Field(default=None, alias="yield")
    curve: dict[str, Any] | None = None
    z_spread: FiniteFloat | None = None

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @model_validator(mode="after")
    def _exactly_one_input(self) -> PriceRequest:
        has_y = self.yield_value is not None
        has_c = self.curve is not None
        if has_y == has_c:
            raise ValueError("Exactly one of `yield` or `curve` must be supplied")
        return self


class YieldRequest(_ApiModel):
    termsheet: TermSheetInput
    settlement_date: date
    price: FiniteFloat = Field(gt=0.0)
    price_type: Literal["CLEAN", "DIRTY"] = "CLEAN"
    calendars: dict[str, CalendarInput] = Field(default_factory=dict)


class SpreadsRequest(_ApiModel):
    termsheet: TermSheetInput
    settlement_date: date
    price: FiniteFloat = Field(gt=0.0)
    price_type: Literal["CLEAN", "DIRTY"] = "CLEAN"
    curve: dict[str, Any]
    calendars: dict[str, CalendarInput] = Field(default_factory=dict)


class BatchPriceRequest(_ApiModel):
    termsheets: list[TermSheetInput]
    market: dict[str, Any]
    calendars: dict[str, CalendarInput] = Field(default_factory=dict)
    outputs: list[str] = Field(default_factory=lambda: ["analytics"])
    include_cashflows: bool = False


class BootstrapCurveRequest(_ApiModel):
    curve_id: str = Field(min_length=1, max_length=256)
    type: Literal["PAR_YIELDS"] = "PAR_YIELDS"
    pillars: list[dict[str, float]] = Field(min_length=1, max_length=600)
    interpolation: str = "LINEAR_ZERO"


class DemandElasticityRequest(_ApiModel):
    trades: list[dict[str, Any]] = Field(min_length=1)
    group_by: list[str] = Field(default_factory=lambda: ["rating_bucket"])


def to_curve_spec(raw: dict[str, Any]) -> CurveSpec:
    return CurveSpec(
        curve_id=str(raw["curve_id"]),
        type=CurveType[str(raw["type"])],
        pillars=tuple(
            CurvePillar(tenor_years=float(p["tenor_years"]), rate=float(p["rate"]))
            for p in raw["pillars"]
        ),
        interpolation=InterpolationMethod[str(raw.get("interpolation", "LINEAR_ZERO"))],
    )


def parse_quote_kind(raw: str) -> QuoteKind:
    return QuoteKind[raw]


def parse_enum_names() -> dict[str, list[Any]]:
    return {
        "day_count": [e.name for e in DayCount],
        "bdc": [e.name for e in BDC],
        "stub": [e.name for e in StubType],
        "frequency": [0, 1, 2, 4, 12],
        "yield_convention": ["STREET", "YF_COMPOUND"],
        "preset": ["NONE", "IN_GSEC", "IN_CORP"],
    }
