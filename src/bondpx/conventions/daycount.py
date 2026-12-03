"""Day-count fractions and day counts for all 8 conventions (T-303)."""

from __future__ import annotations

from datetime import date

from bondpx.conventions.dates import add_months, days_in_month, from_serial, is_leap, to_serial
from bondpx.errors import ConventionError
from bondpx.models.enums import DayCount


def _thirty_360_days(d1: date, d2: date, dc: DayCount, *, is_maturity: bool) -> int:
    y1, m1, day1 = d1.year, d1.month, d1.day
    y2, m2, day2 = d2.year, d2.month, d2.day

    if dc == DayCount.THIRTY_360_US:
        if day1 == 31:
            day1 = 30
        if day2 == 31 and day1 >= 30:
            day2 = 30
    elif dc == DayCount.THIRTY_E_360:
        if day1 == 31:
            day1 = 30
        if day2 == 31:
            day2 = 30
    elif dc == DayCount.THIRTY_E_360_ISDA:
        if day1 == days_in_month(y1, m1):
            day1 = 30
        if day2 == days_in_month(y2, m2) and not (is_maturity and m2 == 2):
            day2 = 30
    else:
        raise ConventionError(f"Not a 30/360 convention: {dc}")

    return 360 * (y2 - y1) + 30 * (m2 - m1) + (day2 - day1)


def _contains_feb29(d1: date, d2: date) -> bool:
    for yr in range(d1.year, d2.year + 1):
        if is_leap(yr):
            feb29 = date(yr, 2, 29)
            if d1 < feb29 <= d2:
                return True
    return False


def _act_act_isda(d1: date, d2: date) -> float:
    total = 0.0
    for yr in range(d1.year, d2.year + 1):
        seg_start = max(d1, date(yr, 1, 1))
        seg_end = min(d2, date(yr + 1, 1, 1))
        days = (seg_end - seg_start).days
        if days > 0:
            denom = 366.0 if is_leap(yr) else 365.0
            total += days / denom
    return total


def _act_act_icma(
    d1: date,
    d2: date,
    *,
    ref_start: date | None,
    ref_end: date | None,
    freq: int | None,
) -> float:
    if ref_start is None or ref_end is None or freq is None or freq <= 0:
        raise ConventionError("ACT_ACT_ICMA requires ref_start, ref_end, and freq > 0")
    ref_len = (ref_end - ref_start).days
    if ref_len <= 0:
        raise ConventionError("ACT_ACT_ICMA requires ref_end > ref_start")
    if d1 >= ref_start and d2 <= ref_end:
        return (d2 - d1).days / (freq * ref_len)

    months = 12 // freq
    total = 0.0
    cur_end = ref_end
    # Step backward from ref_end if interval extends before ref_start
    if d1 < ref_start:
        while cur_end > d1:
            cur_start = add_months(cur_end, -months, eom=False)
            ov_start = max(d1, cur_start)
            ov_end = min(d2, cur_end)
            if ov_end > ov_start:
                sub_len = (cur_end - cur_start).days
                total += (ov_end - ov_start).days / (freq * sub_len)
            cur_end = cur_start
    else:
        cur_start = ref_start
        while cur_start < d2:
            cur_end = add_months(cur_start, months, eom=False)
            ov_start = max(d1, cur_start)
            ov_end = min(d2, cur_end)
            if ov_end > ov_start:
                sub_len = (cur_end - cur_start).days
                total += (ov_end - ov_start).days / (freq * sub_len)
            cur_start = cur_end
    return total


def day_count(
    d1: date | int,
    d2: date | int,
    dc: DayCount,
    *,
    is_maturity: bool = False,
) -> int:
    """Return the day-count numerator between `d1` and `d2`."""
    dt1 = from_serial(d1) if isinstance(d1, int) else d1
    dt2 = from_serial(d2) if isinstance(d2, int) else d2
    if dt2 < dt1:
        raise ConventionError(f"d2 ({dt2}) must be >= d1 ({dt1})")
    if dt1 == dt2:
        return 0
    if dc in (DayCount.THIRTY_360_US, DayCount.THIRTY_E_360, DayCount.THIRTY_E_360_ISDA):
        return _thirty_360_days(dt1, dt2, dc, is_maturity=is_maturity)
    return (dt2 - dt1).days


def year_fraction(
    d1: date | int,
    d2: date | int,
    dc: DayCount,
    *,
    ref_start: date | int | None = None,
    ref_end: date | int | None = None,
    freq: int | None = None,
    is_maturity: bool = False,
) -> float:
    """Compute the year fraction between `d1` and `d2` under convention `dc`."""
    dt1 = from_serial(d1) if isinstance(d1, int) else d1
    dt2 = from_serial(d2) if isinstance(d2, int) else d2
    if dt2 < dt1:
        raise ConventionError(f"d2 ({dt2}) must be >= d1 ({dt1})")
    if dt1 == dt2:
        return 0.0

    if dc in (DayCount.THIRTY_360_US, DayCount.THIRTY_E_360, DayCount.THIRTY_E_360_ISDA):
        return _thirty_360_days(dt1, dt2, dc, is_maturity=is_maturity) / 360.0

    days = (to_serial(dt2) - to_serial(dt1))
    if dc == DayCount.ACT_360:
        return days / 360.0
    if dc == DayCount.ACT_365F:
        return days / 365.0
    if dc == DayCount.ACT_ACT_ISDA:
        return _act_act_isda(dt1, dt2)
    if dc == DayCount.ACT_ACT_ICMA:
        rs = from_serial(ref_start) if isinstance(ref_start, int) else ref_start
        re_ = from_serial(ref_end) if isinstance(ref_end, int) else ref_end
        return _act_act_icma(dt1, dt2, ref_start=rs, ref_end=re_, freq=freq)
    if dc == DayCount.ACT_365_IN:
        denom = 366.0 if _contains_feb29(dt1, dt2) else 365.0
        return days / denom

    raise ConventionError(f"Unsupported DayCount: {dc}")
