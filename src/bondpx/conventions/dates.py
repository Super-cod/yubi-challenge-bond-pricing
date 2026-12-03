"""Date serial utilities with epoch 1970-01-01 (T-204)."""

from __future__ import annotations

from datetime import date

_EPOCH_ORDINAL = 719163  # date(1970, 1, 1).toordinal()


def to_serial(d: date) -> int:
    """Convert a `datetime.date` to days since 1970-01-01."""
    return d.toordinal() - _EPOCH_ORDINAL


def from_serial(serial: int) -> date:
    """Convert days since 1970-01-01 to `datetime.date`."""
    return date.fromordinal(serial + _EPOCH_ORDINAL)


def is_leap(year: int) -> bool:
    """Return True if `year` is a proleptic Gregorian leap year."""
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


def days_in_month(year: int, month: int) -> int:
    """Return the number of days in `(year, month)`."""
    if month in (1, 3, 5, 7, 8, 10, 12):
        return 31
    if month in (4, 6, 9, 11):
        return 30
    if month == 2:
        return 29 if is_leap(year) else 28
    raise ValueError(f"Invalid month: {month}")


def is_month_end(d: date) -> bool:
    """Return True if `d` is the last day of its month."""
    return d.day == days_in_month(d.year, d.month)


def add_months(d: date, months: int, eom: bool = False) -> date:
    """Add `months` (positive or negative) to `d`, clamping day to month length.

    If `eom=True` and `d` is the last day of its month, snap the result to month-end.
    """
    total_months = (d.year * 12 + (d.month - 1)) + months
    new_year, new_month0 = divmod(total_months, 12)
    new_month = new_month0 + 1
    max_day = days_in_month(new_year, new_month)
    new_day = max_day if eom and is_month_end(d) else min(d.day, max_day)
    return date(new_year, new_month, new_day)
