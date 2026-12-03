"""Unit tests for CSV/JSON loaders and validation (T-205)."""

import json
from pathlib import Path

from bondpx.io.loaders import load_calendars, load_market_snapshot, load_termsheets


def test_load_csv_bom_and_bad_rows(tmp_path: Path) -> None:
    csv_path = tmp_path / "termsheets.csv"
    content = (
        "\ufeffbond_id,currency,face_value,issue_date,maturity_date,coupon_rate,frequency,day_count\n"
        "B001,INR,100.0,2024-01-15,2029-01-15,0.0725,2,ACT_ACT_ICMA\n"
        "B002,INR,100.0,2030-01-15,2029-01-15,0.0725,2,ACT_ACT_ICMA\n"
        "B003,INR,100.0,2024-01-15,2029-01-15,0.0725,2,ACT_365F\n"
    )
    csv_path.write_bytes(content.replace("\n", "\r\n").encode("utf-8"))
    res = load_termsheets(csv_path)
    assert [t.bond_id for t in res.valid] == ["B001", "B003"]
    assert len(res.errors) == 1
    assert res.errors[0].bond_id == "B002"


def test_duplicate_bond_id_rejected(tmp_path: Path) -> None:
    json_path = tmp_path / "termsheets.json"
    rows = [
        {
            "bond_id": "DUP",
            "currency": "INR",
            "face_value": 100.0,
            "issue_date": "2024-01-15",
            "maturity_date": "2029-01-15",
            "coupon_rate": 0.07,
            "frequency": 2,
            "day_count": "ACT_365F",
        },
        {
            "bond_id": "DUP",
            "currency": "INR",
            "face_value": 100.0,
            "issue_date": "2024-01-15",
            "maturity_date": "2029-01-15",
            "coupon_rate": 0.08,
            "frequency": 2,
            "day_count": "ACT_365F",
        },
    ]
    json_path.write_text(json.dumps(rows), encoding="utf-8")
    res = load_termsheets(json_path)
    assert res.valid == []
    assert len(res.errors) == 2


def test_header_only_csv(tmp_path: Path) -> None:
    csv_path = tmp_path / "termsheets.csv"
    csv_path.write_text(
        "bond_id,currency,face_value,issue_date,maturity_date,coupon_rate,frequency,day_count\n",
        encoding="utf-8",
    )
    res = load_termsheets(csv_path)
    assert res.valid == []
    assert res.errors == []


def test_load_calendars_and_market(tmp_path: Path) -> None:
    (tmp_path / "calendars.json").write_text(
        json.dumps({"IN_NSE": {"weekend": [5, 6], "valid_until": "2030-12-31"}}),
        encoding="utf-8",
    )
    (tmp_path / "holidays_IN.csv").write_text(
        "calendar_id,date\nIN_NSE,2026-01-26\n", encoding="utf-8"
    )
    cals = load_calendars(tmp_path)
    assert "IN_NSE" in cals
    assert "WEEKENDS_ONLY" in cals

    mkt_path = tmp_path / "market.json"
    mkt_path.write_text(
        json.dumps(
            {
                "as_of": "2026-12-04",
                "settlement_date": None,
                "curves": [
                    {
                        "curve_id": "INR_GSEC",
                        "type": "PAR_YIELDS",
                        "pillars": [{"tenor_years": 1.0, "rate": 0.065}],
                    }
                ],
                "quotes": [{"bond_id": "B001", "kind": "YIELD", "value": 0.07}],
            }
        ),
        encoding="utf-8",
    )
    snap = load_market_snapshot(mkt_path)
    assert len(snap.curves) == 1
    assert len(snap.quotes) == 1
