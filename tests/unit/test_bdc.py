"""Table-driven unit tests for business-day conventions (T-302)."""

from datetime import date

import pytest

from bondpx.conventions.bdc import adjust
from bondpx.conventions.calendar import Calendar
from bondpx.conventions.dates import to_serial
from bondpx.models.enums import BDC


@pytest.mark.parametrize(
    ("raw", "bdc", "expected"),
    [
        (date(2026, 1, 30), BDC.FOLLOWING, date(2026, 1, 30)),
        (date(2026, 1, 31), BDC.UNADJUSTED, date(2026, 1, 31)),
        (date(2026, 1, 31), BDC.FOLLOWING, date(2026, 2, 2)),
        (date(2026, 1, 31), BDC.MODIFIED_FOLLOWING, date(2026, 1, 30)),
        (date(2026, 1, 31), BDC.PRECEDING, date(2026, 1, 30)),
        (date(2026, 2, 1), BDC.MODIFIED_PRECEDING, date(2026, 2, 2)),
        (date(2026, 2, 1), BDC.PRECEDING, date(2026, 1, 30)),
        (date(2026, 2, 1), BDC.FOLLOWING, date(2026, 2, 2)),
        (date(2026, 2, 1), BDC.MODIFIED_FOLLOWING, date(2026, 2, 2)),
        (date(2026, 1, 17), BDC.MODIFIED_FOLLOWING, date(2026, 1, 19)),
        (date(2026, 1, 17), BDC.MODIFIED_PRECEDING, date(2026, 1, 16)),
        (date(2026, 1, 24), BDC.FOLLOWING, date(2026, 1, 27)),  # Mon 26 Jan is holiday
    ],
)
def test_bdc_adjust_table(raw: date, bdc: BDC, expected: date) -> None:
    cal = Calendar(holidays=frozenset({to_serial(date(2026, 1, 26))}))
    assert adjust(to_serial(raw), bdc, cal) == to_serial(expected)
