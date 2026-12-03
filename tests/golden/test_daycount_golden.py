"""Golden day-count tests against QuantLib oracle (T-303, T-701)."""

from datetime import date

import pytest
import QuantLib as ql

from bondpx.conventions.daycount import year_fraction
from bondpx.models.enums import DayCount


def _ql_date(d: date) -> ql.Date:
    return ql.Date(d.day, d.month, d.year)


@pytest.mark.golden
@pytest.mark.parametrize(
    ("dc", "ql_dc"),
    [
        (DayCount.THIRTY_360_US, ql.Thirty360(ql.Thirty360.BondBasis)),
        (DayCount.THIRTY_E_360, ql.Thirty360(ql.Thirty360.EurobondBasis)),
        (DayCount.ACT_360, ql.Actual360()),
        (DayCount.ACT_365F, ql.Actual365Fixed()),
        (DayCount.ACT_ACT_ISDA, ql.ActualActual(ql.ActualActual.ISDA)),
    ],
)
@pytest.mark.parametrize(
    ("d1", "d2"),
    [
        (date(2024, 1, 31), date(2024, 7, 31)),
        (date(2024, 2, 29), date(2025, 2, 28)),
        (date(2023, 11, 15), date(2025, 5, 15)),
        (date(2026, 3, 1), date(2026, 9, 1)),
    ],
)
def test_daycount_matches_quantlib(dc: DayCount, ql_dc: ql.DayCounter, d1: date, d2: date) -> None:
    got = year_fraction(d1, d2, dc)
    expected = ql_dc.yearFraction(_ql_date(d1), _ql_date(d2))
    assert got == pytest.approx(expected, abs=1e-12)
