"""Market data, calendar, quote, and curve domain models (T-203)."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from bondpx.models.enums import CurveType, InterpolationMethod, QuoteKind
from bondpx.models.termsheet import FiniteFloat


class _StrictModel(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, extra="forbid")


class CalendarSpec(_StrictModel):
    calendar_id: str = Field(min_length=1, max_length=256)
    weekend: tuple[int, ...] = (5, 6)
    valid_until: date | None = None
    holidays: frozenset[date] = frozenset()

    @field_validator("weekend")
    @classmethod
    def _check_weekend(cls, v: tuple[int, ...]) -> tuple[int, ...]:
        if any(d < 0 or d > 6 for d in v):
            raise ValueError("weekend days must be in 0..6 (Mon=0..Sun=6)")
        if len(set(v)) >= 7:
            raise ValueError("weekend cannot include all 7 days of the week")
        return tuple(sorted(set(v)))


class CurvePillar(_StrictModel):
    tenor_years: FiniteFloat = Field(gt=0.0, le=100.0)
    rate: FiniteFloat = Field(ge=-0.5, le=2.0)


class CurveSpec(_StrictModel):
    curve_id: str = Field(min_length=1, max_length=256)
    type: CurveType
    pillars: tuple[CurvePillar, ...] = Field(min_length=1, max_length=600)
    interpolation: InterpolationMethod = InterpolationMethod.LINEAR_ZERO

    @model_validator(mode="after")
    def _check_pillars_increasing(self) -> CurveSpec:
        prev = 0.0
        for p in self.pillars:
            if p.tenor_years <= prev:
                raise ValueError("curve pillars tenor_years must be strictly increasing")
            prev = p.tenor_years
        return self


class Quote(_StrictModel):
    bond_id: str = Field(min_length=1, max_length=64)
    kind: QuoteKind
    value: FiniteFloat
    curve_id: str | None = Field(default=None, max_length=256)

    @model_validator(mode="after")
    def _check_z_spread_curve(self) -> Quote:
        if self.kind == QuoteKind.Z_SPREAD and not self.curve_id:
            raise ValueError("Z_SPREAD quote requires curve_id")
        return self


class MarketSnapshot(_StrictModel):
    as_of: date
    settlement_date: date | None = None
    curves: tuple[CurveSpec, ...] = ()
    quotes: tuple[Quote, ...] = ()
