"""Enum definitions and stable integer code tables (T-201).

All integer codes are defined here as the single source of truth and mirrored
into `src/bondpx_core/src/codes.rs` by `scripts/gen_codes.py`.
"""

from __future__ import annotations

from enum import IntEnum


class DayCount(IntEnum):
    THIRTY_360_US = 0
    THIRTY_E_360 = 1
    THIRTY_E_360_ISDA = 2
    ACT_360 = 3
    ACT_365F = 4
    ACT_ACT_ISDA = 5
    ACT_ACT_ICMA = 6
    ACT_365_IN = 7


class BDC(IntEnum):
    UNADJUSTED = 0
    FOLLOWING = 1
    MODIFIED_FOLLOWING = 2
    PRECEDING = 3
    MODIFIED_PRECEDING = 4


class StubType(IntEnum):
    SHORT_FIRST = 0
    LONG_FIRST = 1
    SHORT_LAST = 2
    LONG_LAST = 3


class YieldConvention(IntEnum):
    STREET = 0
    YF_COMPOUND = 1


class Preset(IntEnum):
    NONE = 0
    IN_GSEC = 1
    IN_CORP = 2


class QuoteKind(IntEnum):
    CLEAN_PRICE = 0
    DIRTY_PRICE = 1
    YIELD = 2
    Z_SPREAD = 3


class CurveType(IntEnum):
    PAR_YIELDS = 0
    ZERO_RATES = 1
    DISCOUNT_FACTORS = 2


class InterpolationMethod(IntEnum):
    LINEAR_ZERO = 0
    LOG_LINEAR_DF = 1


class ResultStatus(IntEnum):
    OK = 0
    ERROR = 1


class ErrorCode(IntEnum):
    E_NONE = 0
    E_VALIDATION = 1
    E_CONVENTION = 2
    E_SCHEDULE = 3
    E_SOLVER_NO_CONVERGENCE = 4
    E_MARKET_MISSING_QUOTE = 5
    E_MARKET_CURVE = 6
    E_SETTLED_AFTER_MATURITY = 7
    E_TIMEOUT = 8
    E_INTERNAL = 9


class WarningBit(IntEnum):
    W_CALENDAR_HORIZON = 0
    W_NO_PAR_CURVE = 1
    W_UNKNOWN_QUOTE_BOND = 2
    W_BACKEND_FALLBACK = 3


ALLOWED_FREQUENCIES: frozenset[int] = frozenset({0, 1, 2, 4, 12})
ALLOWED_YIELD_FREQUENCIES: frozenset[int] = frozenset({1, 2, 4, 12})

RUST_EXPORTED_ENUMS: tuple[type[IntEnum], ...] = (
    DayCount,
    BDC,
    StubType,
    YieldConvention,
    QuoteKind,
    ResultStatus,
    ErrorCode,
    WarningBit,
)
