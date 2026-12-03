"""Schedule, cashflow, pricing result, and run report domain models (T-203)."""

from __future__ import annotations

from datetime import date
from typing import Any

from pydantic import BaseModel, ConfigDict

from bondpx.models.enums import ResultStatus


class _StrictModel(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, extra="forbid")


class Period(_StrictModel):
    acc_start: date
    acc_end: date
    pay_date: date
    ref_start: date
    ref_end: date
    is_stub: bool


class Cashflow(_StrictModel):
    bond_id: str
    period_no: int
    acc_start: date
    acc_end: date
    pay_date: date
    year_fraction: float
    coupon_rate: float
    notional_outstanding: float
    coupon_amount: float
    principal_amount: float
    total_amount: float
    is_stub: bool


class PricingResult(_StrictModel):
    bond_id: str
    status: ResultStatus
    error_code: str = ""
    error_message: str = ""
    warnings: tuple[str, ...] = ()
    settlement_date: date | None = None
    outstanding_notional: float = float("nan")
    clean_price: float = float("nan")
    dirty_price: float = float("nan")
    accrued_interest: float = float("nan")
    ytm: float = float("nan")
    ytw: float = float("nan")
    z_spread: float = float("nan")
    g_spread: float = float("nan")
    macaulay_duration: float = float("nan")
    modified_duration: float = float("nan")
    convexity: float = float("nan")
    dv01: float = float("nan")
    yield_elasticity: float = float("nan")
    next_coupon_date: date | None = None
    prev_coupon_date: date | None = None
    backend: str = "python"


class RunReport(_StrictModel):
    run_id: str
    input_sha256: str
    output_sha256: str
    backend: str
    n_bonds: int
    n_ok: int
    n_error: int
    error_counts_by_code: dict[str, int]
    timings_ms: dict[str, float]
    throughput_bonds_per_sec: float
    versions: dict[str, str]
    environment: dict[str, Any]
