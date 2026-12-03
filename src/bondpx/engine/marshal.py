"""Columnar marshalling between Python models and Rust FFI numpy arrays (T-501)."""

from __future__ import annotations

from datetime import date
from typing import Any

import numpy as np
from numpy.typing import NDArray

from bondpx.conventions.calendar import Calendar
from bondpx.conventions.dates import from_serial, to_serial
from bondpx.models.enums import ErrorCode, ResultStatus, WarningBit
from bondpx.models.market import Quote
from bondpx.models.results import PricingResult
from bondpx.models.termsheet import TermSheet
from bondpx.pricing.accrued import derive_settlement_date

_ERR_CODE_STR: dict[int, str] = {int(e): e.name for e in ErrorCode}
_WARN_BITS: tuple[tuple[int, str], ...] = tuple((1 << int(w), w.name) for w in WarningBit)


def marshal_batch(
    termsheets: list[TermSheet],
    quotes_by_id: dict[str, Quote],
    calendars: dict[str, Calendar],
    as_of: date,
    explicit_settlement: date | None,
) -> dict[str, NDArray[Any]]:
    """Flatten `termsheets` and `calendars` into C-contiguous struct-of-arrays."""
    n = len(termsheets)
    cal_ids = sorted(calendars.keys())
    cal_id_to_idx = {cid: idx for idx, cid in enumerate(cal_ids)}

    k = len(cal_ids)
    cal_wmask = np.zeros(k, dtype=np.uint8)
    cal_vu = np.full(k, -1, dtype=np.int32)
    cal_offsets = np.zeros(k + 1, dtype=np.int32)
    cal_dates_list: list[int] = []
    for idx, cid in enumerate(cal_ids):
        c = calendars[cid]
        mask = 0
        for d in c.weekend:
            mask |= 1 << d
        cal_wmask[idx] = mask
        cal_vu[idx] = c.valid_until if c.valid_until is not None else -1
        sorted_hols = sorted(c.holidays)
        cal_dates_list.extend(sorted_hols)
        cal_offsets[idx + 1] = len(cal_dates_list)

    issue = np.empty(n, dtype=np.int32)
    maturity = np.empty(n, dtype=np.int32)
    first_cpn = np.full(n, -1, dtype=np.int32)
    penult_cpn = np.full(n, -1, dtype=np.int32)
    settle = np.empty(n, dtype=np.int32)
    face = np.empty(n, dtype=np.float64)
    coupon_rate = np.empty(n, dtype=np.float64)
    freq = np.empty(n, dtype=np.int32)
    day_count = np.empty(n, dtype=np.int32)
    bdc = np.empty(n, dtype=np.int32)
    maturity_bdc = np.empty(n, dtype=np.int32)
    stub = np.empty(n, dtype=np.int32)
    yield_conv = np.empty(n, dtype=np.int32)
    yield_freq = np.empty(n, dtype=np.int32)
    record_days = np.empty(n, dtype=np.int32)
    eom = np.empty(n, dtype=np.uint8)
    lps = np.empty(n, dtype=np.uint8)
    cal_idx = np.empty(n, dtype=np.int32)
    quote_kind = np.full(n, -1, dtype=np.int32)
    quote_value = np.zeros(n, dtype=np.float64)

    steps_offsets = np.zeros(n + 1, dtype=np.int32)
    steps_dates_list: list[int] = []
    steps_rates_list: list[float] = []

    amort_offsets = np.zeros(n + 1, dtype=np.int32)
    amort_dates_list: list[int] = []
    amort_amounts_list: list[float] = []

    default_cal_idx = cal_id_to_idx.get("WEEKENDS_ONLY", 0)
    default_cal = calendars.get("WEEKENDS_ONLY", Calendar())
    explicit_settle_serial = to_serial(explicit_settlement) if explicit_settlement else None
    lag_cache: dict[tuple[str, int], int] = {}

    for i, ts in enumerate(termsheets):
        issue[i] = to_serial(ts.issue_date)
        maturity[i] = to_serial(ts.maturity_date)
        if ts.first_coupon_date is not None:
            first_cpn[i] = to_serial(ts.first_coupon_date)
        if ts.penultimate_coupon_date is not None:
            penult_cpn[i] = to_serial(ts.penultimate_coupon_date)
        if explicit_settle_serial is not None:
            settle[i] = explicit_settle_serial
        else:
            key = (ts.calendar, ts.settlement_lag)
            cached = lag_cache.get(key)
            if cached is None:
                cal = calendars.get(ts.calendar, default_cal)
                cached = to_serial(derive_settlement_date(as_of, ts.settlement_lag, cal))
                lag_cache[key] = cached
            settle[i] = cached

        face[i] = ts.face_value
        coupon_rate[i] = ts.coupon_rate
        freq[i] = ts.frequency
        day_count[i] = int(ts.day_count)
        bdc[i] = int(ts.bdc)
        maturity_bdc[i] = int(ts.effective_maturity_bdc)
        stub[i] = int(ts.stub)
        yield_conv[i] = int(ts.yield_convention)
        yield_freq[i] = ts.effective_yield_frequency
        record_days[i] = ts.record_days
        eom[i] = 1 if ts.eom else 0
        lps[i] = 1 if ts.last_period_simple else 0
        cal_idx[i] = cal_id_to_idx.get(ts.calendar, default_cal_idx)

        q = quotes_by_id.get(ts.bond_id)
        if q is not None:
            quote_kind[i] = int(q.kind)
            quote_value[i] = q.value

        for st in ts.coupon_steps:
            steps_dates_list.append(to_serial(st.from_date))
            steps_rates_list.append(st.rate)
        steps_offsets[i + 1] = len(steps_dates_list)

        for am in ts.amortization:
            amort_dates_list.append(to_serial(am.pay_date))
            amort_amounts_list.append(am.amount)
        amort_offsets[i + 1] = len(amort_dates_list)

    return {
        "issue": issue,
        "maturity": maturity,
        "first_cpn": first_cpn,
        "penult_cpn": penult_cpn,
        "settle": settle,
        "face": face,
        "coupon_rate": coupon_rate,
        "freq": freq,
        "day_count": day_count,
        "bdc": bdc,
        "maturity_bdc": maturity_bdc,
        "stub": stub,
        "yield_conv": yield_conv,
        "yield_freq": yield_freq,
        "record_days": record_days,
        "eom": eom,
        "last_period_simple": lps,
        "calendar_idx": cal_idx,
        "calendars_weekend_mask": cal_wmask,
        "calendars_valid_until": cal_vu,
        "calendars_offsets": cal_offsets,
        "calendars_dates": np.array(cal_dates_list, dtype=np.int32),
        "steps_offsets": steps_offsets,
        "steps_dates": np.array(steps_dates_list, dtype=np.int32),
        "steps_rates": np.array(steps_rates_list, dtype=np.float64),
        "amort_offsets": amort_offsets,
        "amort_dates": np.array(amort_dates_list, dtype=np.int32),
        "amort_amounts": np.array(amort_amounts_list, dtype=np.float64),
        "quote_kind": quote_kind,
        "quote_value": quote_value,
    }


def unmarshal_results(
    termsheets: list[TermSheet],
    raw: dict[str, object],
    *,
    backend_label: str = "rust",
) -> list[PricingResult]:
    """Convert Rust columnar output dict back to `list[PricingResult]`."""
    status = raw["status"]
    err_code = raw["error_code"]
    err_msg = raw["error_message"]
    w_mask = raw["warnings_mask"]
    settle = raw["settlement_date"]
    out_notional = raw["outstanding_notional"]
    clean = raw["clean_price"]
    dirty = raw["dirty_price"]
    accrued = raw["accrued_interest"]
    ytm = raw["ytm"]
    mac = raw["macaulay_duration"]
    mod = raw["modified_duration"]
    conv = raw["convexity"]
    dv01 = raw["dv01"]
    yel = raw["yield_elasticity"]
    next_c = raw["next_coupon_date"]
    prev_c = raw["prev_coupon_date"]

    results: list[PricingResult] = []
    for i, ts in enumerate(termsheets):
        st = ResultStatus(int(status[i]))  # type: ignore[index]
        ec_int = int(err_code[i])  # type: ignore[index]
        ec_str = "" if st == ResultStatus.OK else _ERR_CODE_STR.get(ec_int, "E_INTERNAL")
        wm = int(w_mask[i])  # type: ignore[index]
        warnings = tuple(sorted(name for bit, name in _WARN_BITS if wm & bit))
        s_ser = int(settle[i])  # type: ignore[index]
        nc_ser = int(next_c[i])  # type: ignore[index]
        pc_ser = int(prev_c[i])  # type: ignore[index]

        results.append(
            PricingResult(
                bond_id=ts.bond_id,
                status=st,
                error_code=ec_str,
                error_message=str(err_msg[i]),  # type: ignore[index]
                warnings=warnings,
                settlement_date=from_serial(s_ser) if s_ser >= 0 else None,
                outstanding_notional=float(out_notional[i]),  # type: ignore[index]
                clean_price=float(clean[i]),  # type: ignore[index]
                dirty_price=float(dirty[i]),  # type: ignore[index]
                accrued_interest=float(accrued[i]),  # type: ignore[index]
                ytm=float(ytm[i]),  # type: ignore[index]
                macaulay_duration=float(mac[i]),  # type: ignore[index]
                modified_duration=float(mod[i]),  # type: ignore[index]
                convexity=float(conv[i]),  # type: ignore[index]
                dv01=float(dv01[i]),  # type: ignore[index]
                yield_elasticity=float(yel[i]),  # type: ignore[index]
                next_coupon_date=from_serial(nc_ser) if nc_ser >= 0 else None,
                prev_coupon_date=from_serial(pc_ser) if pc_ser >= 0 else None,
                backend=backend_label,
            )
        )
    return results
