"""Business-day conventions (T-302)."""

from __future__ import annotations

from bondpx.conventions.calendar import Calendar
from bondpx.conventions.dates import from_serial
from bondpx.errors import ConventionError
from bondpx.models.enums import BDC

_MAX_ADJUST_STEPS = 366


def _step_to_bday(serial: int, step: int, cal: Calendar) -> int:
    cur = serial
    for _ in range(_MAX_ADJUST_STEPS + 1):
        if cal.is_business_day(cur):
            return cur
        cur += step
    raise ConventionError(
        "Exceeded 366 days searching for business day", context={"serial": serial}
    )


def adjust(serial: int, bdc: BDC, cal: Calendar) -> int:
    """Adjust a serial date according to `bdc` and `cal`."""
    if bdc == BDC.UNADJUSTED or cal.is_business_day(serial):
        return serial

    if bdc == BDC.FOLLOWING:
        return _step_to_bday(serial, 1, cal)

    if bdc == BDC.PRECEDING:
        return _step_to_bday(serial, -1, cal)

    orig_month = from_serial(serial).month

    if bdc == BDC.MODIFIED_FOLLOWING:
        fwd = _step_to_bday(serial, 1, cal)
        if from_serial(fwd).month != orig_month:
            return _step_to_bday(serial, -1, cal)
        return fwd

    if bdc == BDC.MODIFIED_PRECEDING:
        bwd = _step_to_bday(serial, -1, cal)
        if from_serial(bwd).month != orig_month:
            return _step_to_bday(serial, 1, cal)
        return bwd

    raise ConventionError(f"Unsupported BDC: {bdc}")
