"""Holiday calendar and business-day arithmetic on serial dates (T-301)."""

from __future__ import annotations

from dataclasses import dataclass

from bondpx.conventions.dates import to_serial
from bondpx.errors import ConventionError
from bondpx.models.market import CalendarSpec

_MAX_CONSECUTIVE_HOLIDAYS = 366


def weekday_from_serial(serial: int) -> int:
    """Return ISO weekday (Mon=0..Sun=6) for serial day (1970-01-01 = Thu = 3)."""
    return (serial + 3) % 7


@dataclass(frozen=True, slots=True)
class Calendar:
    """Immutable holiday calendar operating on integer serial dates."""

    weekend: frozenset[int] = frozenset({5, 6})
    holidays: frozenset[int] = frozenset()
    valid_until: int | None = None

    def __post_init__(self) -> None:
        if len(self.weekend) >= 7:
            raise ConventionError("Calendar weekend cannot include all 7 days of the week")
        if any(d < 0 or d > 6 for d in self.weekend):
            raise ConventionError("Calendar weekend days must be in 0..6")

    @classmethod
    def from_spec(cls, spec: CalendarSpec) -> Calendar:
        return cls(
            weekend=frozenset(spec.weekend),
            holidays=frozenset(to_serial(h) for h in spec.holidays),
            valid_until=to_serial(spec.valid_until) if spec.valid_until is not None else None,
        )

    def is_beyond_horizon(self, serial: int) -> bool:
        return self.valid_until is not None and serial > self.valid_until

    def is_business_day(self, serial: int) -> bool:
        if weekday_from_serial(serial) in self.weekend:
            return False
        if self.is_beyond_horizon(serial):
            return True
        return serial not in self.holidays

    def add_business_days(self, serial: int, n: int) -> int:
        if n == 0:
            return serial
        step = 1 if n > 0 else -1
        remaining = abs(n)
        cur = serial
        while remaining > 0:
            streak = 0
            while True:
                cur += step
                if self.is_business_day(cur):
                    break
                streak += 1
                if streak > _MAX_CONSECUTIVE_HOLIDAYS:
                    raise ConventionError(
                        "Calendar has > 366 consecutive non-business days",
                        context={"serial": cur},
                    )
            remaining -= 1
        return cur

    def business_days_between(self, start_serial: int, end_serial: int) -> int:
        if start_serial == end_serial:
            return 0
        step = 1 if end_serial > start_serial else -1
        count = 0
        cur = start_serial
        while cur != end_serial:
            cur += step
            if self.is_business_day(cur):
                count += step
        return count
