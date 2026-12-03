"""Unit tests for holiday calendar and business-day arithmetic (T-301)."""

from datetime import date

import pytest

from bondpx.conventions.calendar import Calendar, weekday_from_serial
from bondpx.conventions.dates import to_serial
from bondpx.errors import ConventionError


def test_weekday_from_serial() -> None:
    assert weekday_from_serial(to_serial(date(2026, 1, 26))) == 0  # Mon
    assert weekday_from_serial(to_serial(date(2026, 1, 31))) == 5  # Sat
    assert weekday_from_serial(to_serial(date(2026, 2, 1))) == 6   # Sun


def test_add_business_days_and_holidays() -> None:
    hol = to_serial(date(2026, 1, 26))  # Monday
    cal = Calendar(holidays=frozenset({hol}), valid_until=to_serial(date(2026, 12, 31)))
    fri = to_serial(date(2026, 1, 23))
    assert cal.add_business_days(fri, 1) == to_serial(date(2026, 1, 27))
    assert cal.add_business_days(to_serial(date(2026, 1, 27)), -1) == fri
    assert cal.business_days_between(fri, to_serial(date(2026, 1, 27))) == 1


def test_calendar_horizon_and_guards() -> None:
    cal = Calendar(
        holidays=frozenset({to_serial(date(2027, 1, 4))}),
        valid_until=to_serial(date(2026, 12, 31)),
    )
    assert cal.is_beyond_horizon(to_serial(date(2027, 1, 4))) is True
    assert cal.is_business_day(to_serial(date(2027, 1, 4))) is True

    with pytest.raises(ConventionError):
        Calendar(weekend=frozenset(range(7)))

    all_hols = frozenset(range(to_serial(date(2026, 1, 1)), to_serial(date(2027, 2, 1))))
    bad_cal = Calendar(holidays=all_hols)
    with pytest.raises(ConventionError):
        bad_cal.add_business_days(to_serial(date(2026, 1, 1)), 1)
