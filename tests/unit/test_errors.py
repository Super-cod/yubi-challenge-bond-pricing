"""Unit tests for the error hierarchy and warning codes (T-105)."""

from bondpx.errors import (
    ERROR_CODE_TO_CLASS,
    WARNING_CODES,
    BondPxError,
    ValidationError,
)


def test_all_spec_error_codes_mapped() -> None:
    expected = {
        "E_VALIDATION",
        "E_CONVENTION",
        "E_SCHEDULE",
        "E_SOLVER_NO_CONVERGENCE",
        "E_MARKET_MISSING_QUOTE",
        "E_MARKET_CURVE",
        "E_SETTLED_AFTER_MATURITY",
        "E_TIMEOUT",
        "E_INTERNAL",
    }
    assert set(ERROR_CODE_TO_CLASS.keys()) == expected
    for code, cls in ERROR_CODE_TO_CLASS.items():
        assert cls.code == code


def test_error_carries_context() -> None:
    err = ValidationError("bad field", context={"field": "coupon_rate"})
    assert isinstance(err, BondPxError)
    assert err.code == "E_VALIDATION"
    assert err.context == {"field": "coupon_rate"}


def test_warning_codes_present() -> None:
    assert {
        "W_CALENDAR_HORIZON",
        "W_NO_PAR_CURVE",
        "W_UNKNOWN_QUOTE_BOND",
        "W_BACKEND_FALLBACK",
    } == WARNING_CODES
