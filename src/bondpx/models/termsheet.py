"""Immutable Pydantic v2 domain models for bond term sheets (T-203)."""

from __future__ import annotations

import math
import re
from datetime import date
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from bondpx.conventions.presets import PRESET_DEFAULTS
from bondpx.models.enums import (
    ALLOWED_FREQUENCIES,
    ALLOWED_YIELD_FREQUENCIES,
    BDC,
    DayCount,
    Preset,
    StubType,
    YieldConvention,
)

_MIN_DATE = date(1900, 1, 1)
_MAX_DATE = date(2200, 12, 31)
_BOND_ID_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
_CURRENCY_RE = re.compile(r"^[A-Z]{3}$")
_ISIN_RE = re.compile(r"^[A-Z]{2}[A-Z0-9]{9}[0-9]$")

FiniteFloat = Annotated[float, Field(allow_inf_nan=False)]


def _check_date_range(d: date, field_name: str) -> date:
    if d < _MIN_DATE or d > _MAX_DATE:
        raise ValueError(f"{field_name} must be between {_MIN_DATE} and {_MAX_DATE}, got {d}")
    return d


def _validate_isin_checksum(isin: str) -> bool:
    if not _ISIN_RE.match(isin):
        return False
    digits = ""
    for ch in isin[:-1]:
        if ch.isdigit():
            digits += ch
        else:
            digits += str(ord(ch) - ord("A") + 10)
    total = 0
    for idx, ch in enumerate(reversed(digits)):
        val = int(ch)
        if idx % 2 == 0:
            val *= 2
            if val > 9:
                val -= 9
        total += val
    check_digit = (10 - (total % 10)) % 10
    return check_digit == int(isin[-1])


class _StrictModel(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, extra="forbid")


class CouponStep(_StrictModel):
    from_date: date = Field(alias="from")
    rate: FiniteFloat = Field(ge=0.0, le=1.0)

    model_config = ConfigDict(frozen=True, strict=True, extra="forbid", populate_by_name=True)

    @field_validator("from_date")
    @classmethod
    def _check_date(cls, v: date) -> date:
        return _check_date_range(v, "from_date")


class AmortizationEntry(_StrictModel):
    pay_date: date = Field(alias="date")
    amount: FiniteFloat = Field(gt=0.0, le=1e12)

    model_config = ConfigDict(frozen=True, strict=True, extra="forbid", populate_by_name=True)

    @field_validator("pay_date")
    @classmethod
    def _check_date(cls, v: date) -> date:
        return _check_date_range(v, "date")


class CallEvent(_StrictModel):
    call_date: date = Field(alias="date")
    price: FiniteFloat = Field(gt=0.0, le=1e6)

    model_config = ConfigDict(frozen=True, strict=True, extra="forbid", populate_by_name=True)

    @field_validator("call_date")
    @classmethod
    def _check_date(cls, v: date) -> date:
        return _check_date_range(v, "date")


class TermSheet(_StrictModel):
    """Immutable, strictly validated bond term sheet."""

    bond_id: str = Field(min_length=1, max_length=64)
    isin: str | None = Field(default=None, min_length=12, max_length=12)
    currency: str = Field(min_length=3, max_length=3)
    face_value: FiniteFloat = Field(gt=0.0, le=1e12)
    issue_date: date
    maturity_date: date
    coupon_rate: FiniteFloat = Field(ge=0.0, le=1.0)
    frequency: int
    day_count: DayCount
    bdc: BDC = BDC.FOLLOWING
    maturity_bdc: BDC | None = None
    calendar: str = Field(default="WEEKENDS_ONLY", min_length=1, max_length=256)
    eom: bool = False
    stub: StubType = StubType.SHORT_FIRST
    first_coupon_date: date | None = None
    penultimate_coupon_date: date | None = None
    settlement_lag: int = Field(default=1, ge=0, le=30)
    record_days: int = Field(default=0, ge=0, le=60)
    coupon_steps: tuple[CouponStep, ...] = Field(default=(), max_length=600)
    amortization: tuple[AmortizationEntry, ...] = Field(default=(), max_length=600)
    calls: tuple[CallEvent, ...] = Field(default=(), max_length=600)
    yield_convention: YieldConvention = YieldConvention.STREET
    yield_frequency: int | None = None
    last_period_simple: bool = False
    preset: Preset = Preset.NONE

    @model_validator(mode="before")
    @classmethod
    def _apply_preset_and_defaults(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        out = dict(data)
        preset_raw = out.get("preset", Preset.NONE)
        try:
            preset = preset_raw if isinstance(preset_raw, Preset) else Preset[str(preset_raw)]
        except KeyError:
            return out
        for k, v in PRESET_DEFAULTS.get(preset, {}).items():
            if out.get(k) is None:
                out[k] = v
        out["preset"] = preset
        return out

    @field_validator("bond_id")
    @classmethod
    def _check_bond_id(cls, v: str) -> str:
        if not _BOND_ID_RE.match(v):
            raise ValueError(f"bond_id must match ^[A-Za-z0-9_.-]{{1,64}}$, got {v!r}")
        return v

    @field_validator("isin")
    @classmethod
    def _check_isin(cls, v: str | None) -> str | None:
        if v is not None and not _validate_isin_checksum(v):
            raise ValueError(f"isin failed format/checksum validation: {v!r}")
        return v

    @field_validator("currency")
    @classmethod
    def _check_currency(cls, v: str) -> str:
        if not _CURRENCY_RE.match(v):
            raise ValueError(f"currency must be 3 uppercase ISO-4217 letters, got {v!r}")
        return v

    @field_validator("issue_date", "maturity_date", "first_coupon_date", "penultimate_coupon_date")
    @classmethod
    def _check_dates(cls, v: date | None, info: Any) -> date | None:
        if v is not None:
            _check_date_range(v, str(info.field_name))
        return v

    @field_validator("frequency")
    @classmethod
    def _check_frequency(cls, v: int) -> int:
        if v not in ALLOWED_FREQUENCIES:
            raise ValueError(f"frequency must be in {sorted(ALLOWED_FREQUENCIES)}, got {v}")
        return v

    @field_validator("yield_frequency")
    @classmethod
    def _check_yield_frequency(cls, v: int | None) -> int | None:
        if v is not None and v not in ALLOWED_YIELD_FREQUENCIES:
            raise ValueError(
                f"yield_frequency must be in {sorted(ALLOWED_YIELD_FREQUENCIES)}, got {v}"
            )
        return v

    @model_validator(mode="after")
    def _validate_cross_fields(self) -> TermSheet:
        if self.issue_date >= self.maturity_date:
            raise ValueError("issue_date must be strictly before maturity_date")

        if self.frequency == 0 and self.coupon_rate != 0.0:
            raise ValueError("frequency=0 (zero-coupon) requires coupon_rate == 0")
        if self.coupon_rate == 0.0 and self.frequency != 0 and not self.coupon_steps:
            raise ValueError("coupon_rate=0 requires frequency=0 (zero-coupon)")
        if self.coupon_rate > 0.0 and self.frequency == 0:
            raise ValueError("coupon_rate > 0 requires frequency > 0")

        if self.first_coupon_date is not None and not (
            self.issue_date < self.first_coupon_date <= self.maturity_date
        ):
            raise ValueError("first_coupon_date must be in (issue_date, maturity_date]")

        if self.penultimate_coupon_date is not None:
            lower = self.first_coupon_date or self.issue_date
            if not (lower < self.penultimate_coupon_date < self.maturity_date):
                raise ValueError(
                    "penultimate_coupon_date must be strictly between "
                    "first_coupon_date/issue_date and maturity_date"
                )

        prev_step: date | None = None
        for step in self.coupon_steps:
            if not (self.issue_date < step.from_date < self.maturity_date):
                raise ValueError("coupon_steps dates must be strictly within (issue, maturity)")
            if prev_step is not None and step.from_date <= prev_step:
                raise ValueError("coupon_steps dates must be strictly increasing")
            prev_step = step.from_date

        if self.amortization:
            total_amort = sum(a.amount for a in self.amortization)
            if not math.isclose(total_amort, self.face_value, rel_tol=0.0, abs_tol=1e-9):
                raise ValueError(
                    f"amortization amounts sum ({total_amort}) must equal face_value "
                    f"({self.face_value}) within 1e-9"
                )
            for a in self.amortization:
                if not (self.issue_date < a.pay_date <= self.maturity_date):
                    raise ValueError("amortization dates must be in (issue_date, maturity_date]")

        prev_call: date | None = None
        for call in self.calls:
            if not (self.issue_date < call.call_date < self.maturity_date):
                raise ValueError("calls dates must be strictly within (issue_date, maturity_date)")
            if prev_call is not None and call.call_date <= prev_call:
                raise ValueError("calls dates must be strictly increasing")
            prev_call = call.call_date

        return self

    @property
    def effective_maturity_bdc(self) -> BDC:
        return self.maturity_bdc if self.maturity_bdc is not None else self.bdc

    @property
    def effective_yield_frequency(self) -> int:
        if self.yield_frequency is not None:
            return self.yield_frequency
        return self.frequency if self.frequency > 0 else 1
