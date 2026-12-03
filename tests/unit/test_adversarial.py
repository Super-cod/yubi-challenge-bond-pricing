"""Adversarial input and edge-case tests (T-703)."""

from datetime import date

import pytest

from bondpx.conventions.calendar import Calendar
from bondpx.engine.backend import PythonBatchBackend, RustBatchBackend
from bondpx.models.enums import DayCount, QuoteKind, ResultStatus
from bondpx.models.market import Quote
from bondpx.models.termsheet import TermSheet


@pytest.mark.parametrize("backend_cls", [PythonBatchBackend, RustBatchBackend])
def test_settled_after_maturity_and_missing_quote_per_row_errors(
    backend_cls: type[PythonBatchBackend] | type[RustBatchBackend],
    rust_core: object,
) -> None:
    _ = rust_core
    ts_ok = TermSheet(
        bond_id="OK1",
        currency="INR",
        face_value=100.0,
        issue_date=date(2024, 1, 15),
        maturity_date=date(2029, 1, 15),
        coupon_rate=0.07,
        frequency=2,
        day_count=DayCount.ACT_365F,
    )
    ts_mat = ts_ok.model_copy(update={"bond_id": "MAT", "maturity_date": date(2026, 1, 15)})
    ts_noq = ts_ok.model_copy(update={"bond_id": "NOQ"})

    quotes = {
        "OK1": Quote(bond_id="OK1", kind=QuoteKind.YIELD, value=0.07),
        "MAT": Quote(bond_id="MAT", kind=QuoteKind.YIELD, value=0.07),
    }
    res = backend_cls().price_batch(
        [ts_ok, ts_mat, ts_noq],
        quotes,
        {"WEEKENDS_ONLY": Calendar()},
        date(2026, 12, 4),
        None,
        {},
    )
    assert [r.status for r in res] == [ResultStatus.OK, ResultStatus.ERROR, ResultStatus.ERROR]
    assert res[1].error_code == "E_SETTLED_AFTER_MATURITY"
    assert res[2].error_code == "E_MARKET_MISSING_QUOTE"
