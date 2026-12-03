"""Convention presets for Indian G-Sec and corporate bonds (T-203).

Note: Preset rules are provided as named defaults; verify against current
SEBI / FIMMDA / RBI regulations before production use.
"""

from __future__ import annotations

from typing import Any

from bondpx.models.enums import BDC, DayCount, Preset, YieldConvention

PRESET_DEFAULTS: dict[Preset, dict[str, Any]] = {
    Preset.NONE: {},
    Preset.IN_GSEC: {
        "day_count": DayCount.THIRTY_360_US,
        "frequency": 2,
        "bdc": BDC.FOLLOWING,
        "yield_convention": YieldConvention.STREET,
    },
    Preset.IN_CORP: {
        "day_count": DayCount.ACT_365_IN,
        "bdc": BDC.FOLLOWING,
        "maturity_bdc": BDC.PRECEDING,
        "yield_convention": YieldConvention.YF_COMPOUND,
        "yield_frequency": 1,
    },
}
