"""Unit tests for Pydantic domain models and constraints (T-203)."""

from datetime import date

import pytest
from pydantic import ValidationError as PydanticValidationError

from bondpx.models.enums import BDC, CurveType, DayCount, Preset, QuoteKind, YieldConvention
from bondpx.models.market import CurvePillar, CurveSpec, MarketSnapshot, Quote
from bondpx.models.termsheet import TermSheet


def _base_ts(**overrides: object) -> dict[str, object]:
    data: dict[str, object] = {
        "bond_id": "B001",
        "currency": "INR",
        "face_value": 100.0,
        "issue_date": date(2024, 1, 15),
        "maturity_date": date(2029, 1, 15),
        "coupon_rate": 0.0725,
        "frequency": 2,
        "day_count": DayCount.ACT_ACT_ICMA,
    }
    data.update(overrides)
    return data


def test_valid_termsheet_and_isin() -> None:
    ts = TermSheet.model_validate(_base_ts(isin="US0378331005"))
    assert ts.bond_id == "B001"
    assert ts.effective_maturity_bdc == BDC.FOLLOWING
    assert ts.effective_yield_frequency == 2


def test_preset_in_corp_and_override() -> None:
    ts = TermSheet.model_validate(
        {
            "bond_id": "CORP1",
            "currency": "INR",
            "face_value": 1000.0,
            "issue_date": date(2024, 1, 1),
            "maturity_date": date(2027, 1, 1),
            "coupon_rate": 0.08,
            "frequency": 1,
            "preset": Preset.IN_CORP,
        }
    )
    assert ts.day_count == DayCount.ACT_365_IN
    assert ts.effective_maturity_bdc == BDC.PRECEDING
    assert ts.yield_convention == YieldConvention.YF_COMPOUND
    assert ts.effective_yield_frequency == 1


@pytest.mark.parametrize(
    "overrides",
    [
        {"bond_id": "bad id!"},
        {"isin": "US0378331006"},
        {"currency": "inr"},
        {"face_value": 0.0},
        {"face_value": float("nan")},
        {"face_value": 1e13},
        {"issue_date": date(2030, 1, 1)},
        {"frequency": 0, "coupon_rate": 0.05},
        {"frequency": 2, "coupon_rate": 0.0},
        {"frequency": 3},
        {"first_coupon_date": date(2023, 1, 1)},
        {
            "coupon_steps": [
                {"from": date(2025, 1, 1), "rate": 0.08},
                {"from": date(2025, 1, 1), "rate": 0.09},
            ]
        },
        {"amortization": [{"date": date(2029, 1, 15), "amount": 50.0}]},
        {"calls": [{"date": date(2029, 1, 15), "price": 100.0}]},
        {"unknown_col": 1},
    ],
)
def test_invalid_termsheet_constraints(overrides: dict[str, object]) -> None:
    with pytest.raises(PydanticValidationError):
        TermSheet.model_validate(_base_ts(**overrides))


def test_market_models() -> None:
    snap = MarketSnapshot(
        as_of=date(2026, 12, 4),
        curves=(
            CurveSpec(
                curve_id="INR_GSEC",
                type=CurveType.PAR_YIELDS,
                pillars=(CurvePillar(tenor_years=1.0, rate=0.065),),
            ),
        ),
        quotes=(Quote(bond_id="B001", kind=QuoteKind.YIELD, value=0.07),),
    )
    assert snap.curves[0].curve_id == "INR_GSEC"
