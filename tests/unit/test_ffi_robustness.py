"""FFI robustness tests for malformed array inputs into `bondpx._core` (T-709)."""

from datetime import date

import numpy as np
import pytest

from bondpx.conventions.calendar import Calendar
from bondpx.engine.marshal import marshal_batch
from bondpx.models.enums import DayCount, QuoteKind
from bondpx.models.market import Quote
from bondpx.models.termsheet import TermSheet


def _one_cols() -> dict[str, np.ndarray]:
    ts = TermSheet(
        bond_id="FFI1",
        currency="INR",
        face_value=100.0,
        issue_date=date(2024, 1, 15),
        maturity_date=date(2029, 1, 15),
        coupon_rate=0.07,
        frequency=2,
        day_count=DayCount.ACT_365F,
    )
    q = {"FFI1": Quote(bond_id="FFI1", kind=QuoteKind.YIELD, value=0.07)}
    return marshal_batch([ts], q, {"WEEKENDS_ONLY": Calendar()}, date(2026, 12, 4), None)


def test_ffi_rejects_mismatched_lengths_and_bad_csr(rust_core: object) -> None:
    cols = _one_cols()
    bad_len = dict(cols)
    bad_len["face"] = np.array([100.0, 200.0], dtype=np.float64)
    with pytest.raises(ValueError, match="face"):
        rust_core.price_batch(bad_len)  # type: ignore[attr-defined]

    bad_csr = dict(cols)
    bad_csr["steps_offsets"] = np.array([0, 5], dtype=np.int32)
    with pytest.raises(ValueError, match="steps_offsets"):
        rust_core.price_batch(bad_csr)  # type: ignore[attr-defined]

    bad_cidx = dict(cols)
    bad_cidx["calendar_idx"] = np.array([99], dtype=np.int32)
    with pytest.raises(ValueError, match="calendar_idx"):
        rust_core.price_batch(bad_cidx)  # type: ignore[attr-defined]
