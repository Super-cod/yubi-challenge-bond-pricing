"""Unit tests for seeded synthetic data generator (T-207)."""

import hashlib
from pathlib import Path

from bondpx.io.datagen import generate_dataset
from bondpx.io.loaders import load_calendars, load_market_snapshot, load_termsheets


def test_datagen_deterministic_and_valid(tmp_path: Path) -> None:
    d1 = tmp_path / "run1"
    d2 = tmp_path / "run2"
    generate_dataset(seed=42, count=50, out_dir=d1)
    generate_dataset(seed=42, count=50, out_dir=d2)

    files = ("termsheets.csv", "market.json", "calendars.json", "holidays_IN.csv", "trades.csv")
    for fname in files:
        h1 = hashlib.sha256((d1 / fname).read_bytes()).hexdigest()
        h2 = hashlib.sha256((d2 / fname).read_bytes()).hexdigest()
        assert h1 == h2

    cals = load_calendars(d1)
    res = load_termsheets(d1 / "termsheets.csv", known_calendars=frozenset(cals.keys()))
    assert len(res.valid) == 50
    assert res.errors == []
    snap = load_market_snapshot(d1 / "market.json")
    assert len(snap.quotes) == 50
