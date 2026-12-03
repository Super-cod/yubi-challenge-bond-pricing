"""Seeded synthetic term-sheet, market, calendar, and trade generator (T-207)."""

from __future__ import annotations

import csv
import json
from datetime import date, timedelta
from pathlib import Path

import numpy as np
from numpy.random import PCG64, Generator

from bondpx.models.enums import BDC, DayCount, StubType

_DAY_COUNTS = tuple(dc.name for dc in DayCount)
_BDCS = tuple(b.name for b in BDC)
_STUBS = tuple(s.name for s in StubType)
_FREQS = (0, 1, 2, 4, 12)
_FREQ_WEIGHTS = (0.10, 0.25, 0.45, 0.15, 0.05)


def generate_dataset(seed: int, count: int, out_dir: Path) -> None:
    """Generate deterministic synthetic dataset for `count` bonds into `out_dir`."""
    out_dir.mkdir(parents=True, exist_ok=True)
    rng = Generator(PCG64(seed))

    # 1. Calendars + synthetic Indian holidays (labelled SYNTHETIC)
    cal_valid_until = "2060-12-31"
    calendars_cfg = {
        "IN_NSE": {"weekend": [5, 6], "valid_until": cal_valid_until, "synthetic": True}
    }
    (out_dir / "calendars.json").write_text(
        json.dumps(calendars_cfg, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    holidays: set[date] = set()
    for yr in range(2015, 2061):
        for m, d in ((1, 26), (8, 15), (10, 2)):
            dt = date(yr, m, d)
            if dt.weekday() < 5:
                holidays.add(dt)
        # Add 6 deterministic synthetic weekday holidays per year
        for _ in range(6):
            day_offset = int(rng.integers(0, 365))
            dt = date(yr, 1, 1) + timedelta(days=day_offset)
            if dt.weekday() < 5:
                holidays.add(dt)

    with (out_dir / "holidays_IN.csv").open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["calendar_id", "date"])
        for h in sorted(holidays):
            w.writerow(["IN_NSE", h.isoformat()])

    # 2. Vectorized term sheets + quotes
    as_of = date(2026, 12, 4)
    issue_offsets = rng.integers(0, 365 * 11, size=count)
    tenor_days = rng.integers(180, 365 * 30, size=count)
    freqs = rng.choice(_FREQS, size=count, p=_FREQ_WEIGHTS)
    dc_idx = rng.integers(0, len(_DAY_COUNTS), size=count)
    bdc_idx = rng.integers(0, len(_BDCS), size=count)
    stub_idx = rng.integers(0, len(_STUBS), size=count)
    eom_flags = rng.random(count) < 0.25
    raw_coupons = np.round(rng.uniform(0.02, 0.14, size=count), 6)
    kind_idx = rng.integers(0, 3, size=count)  # 0=YIELD, 1=CLEAN_PRICE, 2=Z_SPREAD
    raw_yields = np.round(rng.uniform(0.03, 0.13, size=count), 6)
    raw_zspreads = np.round(rng.uniform(0.0, 0.04, size=count), 6)
    feature_roll = rng.random(count)

    base_issue = date(2015, 1, 1)
    quotes: list[dict[str, object]] = []
    bond_ids: list[str] = []

    ts_path = out_dir / "termsheets.csv"
    with ts_path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(
            [
                "bond_id",
                "currency",
                "face_value",
                "issue_date",
                "maturity_date",
                "coupon_rate",
                "frequency",
                "day_count",
                "bdc",
                "calendar",
                "eom",
                "stub",
                "coupon_steps",
                "amortization",
                "calls",
            ]
        )
        for i in range(count):
            bid = f"B{i + 1:07d}"
            bond_ids.append(bid)
            iss = base_issue + timedelta(days=int(issue_offsets[i]))
            mat = iss + timedelta(days=int(tenor_days[i]))
            if mat <= as_of + timedelta(days=30):
                mat = as_of + timedelta(days=int(rng.integers(90, 365 * 10)))

            freq = int(freqs[i])
            cpn = 0.0 if freq == 0 else float(raw_coupons[i])

            steps_json = ""
            amort_json = ""
            calls_json = ""
            r = float(feature_roll[i])
            span_days = (mat - iss).days
            if freq > 0 and span_days > 400:
                mid = iss + timedelta(days=span_days // 2)
                if r < 0.10:
                    steps_json = json.dumps(
                        [{"from": mid.isoformat(), "rate": round(min(cpn + 0.01, 0.2), 6)}]
                    )
                elif r < 0.20:
                    amort_json = json.dumps(
                        [
                            {"date": mid.isoformat(), "amount": 50.0},
                            {"date": mat.isoformat(), "amount": 50.0},
                        ]
                    )
                elif r < 0.35:
                    calls_json = json.dumps([{"date": mid.isoformat(), "price": 101.0}])

            w.writerow(
                [
                    bid,
                    "INR",
                    "100.0",
                    iss.isoformat(),
                    mat.isoformat(),
                    f"{cpn:.6f}",
                    str(freq),
                    _DAY_COUNTS[int(dc_idx[i])],
                    _BDCS[int(bdc_idx[i])],
                    "IN_NSE",
                    "true" if bool(eom_flags[i]) else "false",
                    _STUBS[int(stub_idx[i])],
                    steps_json,
                    amort_json,
                    calls_json,
                ]
            )

            if count <= 50_000:
                k = int(kind_idx[i])
                y = float(raw_yields[i])
                if k == 0:
                    quotes.append({"bond_id": bid, "kind": "YIELD", "value": y})
                elif k == 1:
                    tenor_y = max(0.25, (mat - as_of).days / 365.0)
                    px = float(np.clip(100.0 + (cpn - y) * tenor_y * 0.8, 40.0, 160.0))
                    quotes.append({"bond_id": bid, "kind": "CLEAN_PRICE", "value": round(px, 6)})
                else:
                    quotes.append(
                        {
                            "bond_id": bid,
                            "kind": "Z_SPREAD",
                            "value": float(raw_zspreads[i]),
                            "curve_id": "INR_GSEC",
                        }
                    )

    # 3. market.json
    market_obj = {
        "as_of": as_of.isoformat(),
        "settlement_date": None,
        "curves": [
            {
                "curve_id": "INR_GSEC",
                "type": "PAR_YIELDS",
                "interpolation": "LINEAR_ZERO",
                "pillars": [
                    {"tenor_years": 0.25, "rate": 0.0640},
                    {"tenor_years": 1.0, "rate": 0.0665},
                    {"tenor_years": 3.0, "rate": 0.0685},
                    {"tenor_years": 5.0, "rate": 0.0705},
                    {"tenor_years": 10.0, "rate": 0.0720},
                    {"tenor_years": 30.0, "rate": 0.0735},
                ],
            }
        ],
        "quotes": quotes,
    }
    (out_dir / "market.json").write_text(
        json.dumps(market_obj, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    # 4. trades.csv + test-only metadata JSON
    eps_true = -2.4
    n_trades = min(max(count, 200), 2000)
    ratings = ("AAA", "AA", "A")
    tenors = ("SHORT", "MID", "LONG")
    with (out_dir / "trades.csv").open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(
            [
                "trade_id",
                "bond_id",
                "trade_date",
                "clean_price",
                "quantity",
                "side",
                "rating_bucket",
                "tenor_bucket",
            ]
        )
        for t in range(n_trades):
            bid = bond_ids[t % len(bond_ids)] if bond_ids else "B0000001"
            px = float(rng.uniform(85.0, 115.0))
            noise = float(rng.normal(0.0, 0.05))
            log_q = 12.0 + eps_true * float(np.log(px)) + noise
            qty = max(1.0, float(np.exp(log_q)))
            w.writerow(
                [
                    f"TR{t + 1:06d}",
                    bid,
                    as_of.isoformat(),
                    f"{px:.4f}",
                    f"{qty:.2f}",
                    "BUY" if t % 2 == 0 else "SELL",
                    ratings[t % len(ratings)],
                    tenors[(t // 3) % len(tenors)],
                ]
            )

    (out_dir / "datagen_meta.json").write_text(
        json.dumps({"seed": seed, "count": count, "eps_true": eps_true}, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
