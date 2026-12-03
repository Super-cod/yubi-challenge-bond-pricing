"""Shared error hierarchy and warning codes for bondpx (T-105)."""

from __future__ import annotations

from typing import Any, ClassVar


class BondPxError(Exception):
    """Base exception for all bondpx domain and runtime errors."""

    code: ClassVar[str] = "E_INTERNAL"

    def __init__(self, message: str, *, context: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.context: dict[str, Any] = dict(context) if context is not None else {}


class ValidationError(BondPxError):
    """Input schema or cross-field validation failure."""

    code: ClassVar[str] = "E_VALIDATION"


class ConventionError(BondPxError):
    """Invalid day-count, calendar, or business-day convention."""

    code: ClassVar[str] = "E_CONVENTION"


class ScheduleError(BondPxError):
    """Invalid or unconstructible coupon/cashflow schedule."""

    code: ClassVar[str] = "E_SCHEDULE"


class SolverError(BondPxError):
    """Root-finding solver failed to converge."""

    code: ClassVar[str] = "E_SOLVER_NO_CONVERGENCE"


class MarketDataError(BondPxError):
    """Base class for market data quote and curve errors."""

    code: ClassVar[str] = "E_MARKET_MISSING_QUOTE"


class MarketCurveError(MarketDataError):
    """Missing, invalid, or unbootstrappable market curve."""

    code: ClassVar[str] = "E_MARKET_CURVE"


class SettledAfterMaturityError(BondPxError):
    """Settlement date is on or after maturity date."""

    code: ClassVar[str] = "E_SETTLED_AFTER_MATURITY"


class RequestTimeoutError(BondPxError):
    """API compute request exceeded configured timeout."""

    code: ClassVar[str] = "E_TIMEOUT"


class BackendError(BondPxError):
    """Native backend or FFI boundary failure."""

    code: ClassVar[str] = "E_INTERNAL"


ERROR_CODE_TO_CLASS: dict[str, type[BondPxError]] = {
    "E_VALIDATION": ValidationError,
    "E_CONVENTION": ConventionError,
    "E_SCHEDULE": ScheduleError,
    "E_SOLVER_NO_CONVERGENCE": SolverError,
    "E_MARKET_MISSING_QUOTE": MarketDataError,
    "E_MARKET_CURVE": MarketCurveError,
    "E_SETTLED_AFTER_MATURITY": SettledAfterMaturityError,
    "E_TIMEOUT": RequestTimeoutError,
    "E_INTERNAL": BondPxError,
}

WARNING_CODES: frozenset[str] = frozenset(
    {
        "W_CALENDAR_HORIZON",
        "W_NO_PAR_CURVE",
        "W_UNKNOWN_QUOTE_BOND",
        "W_BACKEND_FALLBACK",
    }
)
