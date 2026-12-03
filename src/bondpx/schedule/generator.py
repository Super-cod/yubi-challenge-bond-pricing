"""Coupon schedule generator supporting stubs, EOM, and explicit boundaries (T-304)."""

from __future__ import annotations

from datetime import date

from bondpx.conventions.bdc import adjust
from bondpx.conventions.calendar import Calendar
from bondpx.conventions.dates import add_months, from_serial, to_serial
from bondpx.errors import ScheduleError
from bondpx.models.enums import BDC, StubType
from bondpx.models.results import Period
from bondpx.models.termsheet import TermSheet

_MAX_PERIODS = 1200


def _adj(d: date, bdc: BDC, cal: Calendar) -> date:
    return from_serial(adjust(to_serial(d), bdc, cal))


def _generate_backward(
    issue: date,
    maturity: date,
    months: int,
    eom: bool,
    long_first: bool,
    first_cpn: date | None,
    penult_cpn: date | None,
) -> list[tuple[date, date, date, date, bool]]:
    """Return list of `(acc_start, acc_end, ref_start, ref_end, is_stub)`."""
    if penult_cpn is not None:
        dates: list[date] = [maturity, penult_cpn]
        anchor = penult_cpn
        k = 1
    else:
        dates = [maturity]
        anchor = maturity
        k = 1

    limit = first_cpn if first_cpn is not None else issue
    while True:
        prev = add_months(anchor, -k * months, eom=eom)
        if prev < limit:
            break
        dates.append(prev)
        if prev == limit:
            break
        k += 1
        if len(dates) > _MAX_PERIODS:
            raise ScheduleError("Schedule exceeded 1200 periods")

    if first_cpn is not None and first_cpn < dates[-1]:
        dates.append(first_cpn)

    dates.reverse()  # Now ascending, ending at maturity

    periods: list[tuple[date, date, date, date, bool]] = []
    first_boundary = dates[0]
    if first_boundary == issue:
        for i in range(len(dates) - 1):
            s, e = dates[i], dates[i + 1]
            is_last_stub = i == len(dates) - 2 and penult_cpn is not None
            periods.append((s, e, s, e, is_last_stub))
        return periods

    # Residual [issue, first_boundary]
    if long_first and len(dates) >= 2:
        second_boundary = dates[1]
        ref_s = add_months(second_boundary, -months, eom=eom)
        periods.append((issue, second_boundary, ref_s, second_boundary, True))
        for i in range(1, len(dates) - 1):
            s, e = dates[i], dates[i + 1]
            periods.append((s, e, s, e, False))
    else:
        ref_s = add_months(first_boundary, -months, eom=eom)
        periods.append((issue, first_boundary, ref_s, first_boundary, True))
        for i in range(len(dates) - 1):
            s, e = dates[i], dates[i + 1]
            periods.append((s, e, s, e, False))
    return periods


def _generate_forward(
    issue: date,
    maturity: date,
    months: int,
    eom: bool,
    long_last: bool,
    first_cpn: date | None,
) -> list[tuple[date, date, date, date, bool]]:
    if first_cpn is not None:
        dates = [issue, first_cpn]
        anchor = first_cpn
        k = 1
    else:
        dates = [issue]
        anchor = issue
        k = 1

    while True:
        nxt = add_months(anchor, k * months, eom=eom)
        if nxt >= maturity:
            break
        dates.append(nxt)
        k += 1
        if len(dates) > _MAX_PERIODS:
            raise ScheduleError("Schedule exceeded 1200 periods")

    last_boundary = dates[-1]
    if last_boundary == maturity:
        return [
            (dates[i], dates[i + 1], dates[i], dates[i + 1], False)
            for i in range(len(dates) - 1)
        ]

    periods: list[tuple[date, date, date, date, bool]] = []
    if long_last and len(dates) >= 2:
        for i in range(len(dates) - 2):
            s, e = dates[i], dates[i + 1]
            periods.append((s, e, s, e, False))
        prev_b = dates[-2]
        ref_e = add_months(prev_b, months, eom=eom)
        periods.append((prev_b, maturity, prev_b, ref_e, True))
    else:
        for i in range(len(dates) - 1):
            s, e = dates[i], dates[i + 1]
            is_first_stub = i == 0 and first_cpn is not None
            periods.append((s, e, s, e, is_first_stub))
        ref_e = add_months(last_boundary, months, eom=eom)
        periods.append((last_boundary, maturity, last_boundary, ref_e, True))
    return periods


def generate_schedule(
    ts: TermSheet,
    cal: Calendar,
    *,
    adjust_accrual: bool = False,
) -> list[Period]:
    """Generate coupon accrual and payment periods for `ts`."""
    if ts.frequency == 0:
        pay = _adj(ts.maturity_date, ts.effective_maturity_bdc, cal)
        return [
            Period(
                acc_start=ts.issue_date,
                acc_end=ts.maturity_date,
                pay_date=pay,
                ref_start=ts.issue_date,
                ref_end=ts.maturity_date,
                is_stub=False,
            )
        ]

    months = 12 // ts.frequency
    if ts.stub in (StubType.SHORT_FIRST, StubType.LONG_FIRST):
        raw = _generate_backward(
            ts.issue_date,
            ts.maturity_date,
            months,
            ts.eom,
            ts.stub == StubType.LONG_FIRST,
            ts.first_coupon_date,
            ts.penultimate_coupon_date,
        )
    else:
        raw = _generate_forward(
            ts.issue_date,
            ts.maturity_date,
            months,
            ts.eom,
            ts.stub == StubType.LONG_LAST,
            ts.first_coupon_date,
        )

    if len(raw) > _MAX_PERIODS:
        raise ScheduleError(f"Schedule has {len(raw)} periods, exceeding cap {_MAX_PERIODS}")

    out: list[Period] = []
    n = len(raw)
    mat_bdc = ts.effective_maturity_bdc
    for idx, (acc_s, acc_e, ref_s, ref_e, is_stub) in enumerate(raw):
        is_last = idx == n - 1
        pay_bdc = mat_bdc if is_last else ts.bdc
        pay_d = _adj(acc_e, pay_bdc, cal)
        if adjust_accrual:
            acc_s_adj = acc_s if idx == 0 else _adj(acc_s, ts.bdc, cal)
            acc_e_adj = _adj(acc_e, pay_bdc, cal)
        else:
            acc_s_adj, acc_e_adj = acc_s, acc_e
        out.append(
            Period(
                acc_start=acc_s_adj,
                acc_end=acc_e_adj,
                pay_date=pay_d,
                ref_start=ref_s,
                ref_end=ref_e,
                is_stub=is_stub,
            )
        )
    return out
