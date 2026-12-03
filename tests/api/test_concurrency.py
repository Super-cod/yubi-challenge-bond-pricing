"""API concurrency test verifying stateless thread-safe execution (T-710)."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from bondpx.api.app import create_app


@pytest.mark.api
def test_concurrent_api_requests() -> None:
    client = TestClient(create_app())
    payload = {
        "termsheet": {
            "bond_id": "CONC1",
            "currency": "INR",
            "face_value": 100.0,
            "issue_date": "2024-01-15",
            "maturity_date": "2029-01-15",
            "coupon_rate": 0.08,
            "frequency": 2,
            "day_count": "ACT_ACT_ICMA",
        },
        "settlement_date": "2025-01-15",
        "yield": 0.08,
    }

    def _call(_: int) -> float:
        r = client.post("/v1/price", json=payload)
        assert r.status_code == 200
        return float(r.json()["clean_price"])

    with ThreadPoolExecutor(max_workers=8) as pool:
        prices = list(pool.map(_call, range(24)))
    assert all(abs(p - 100.0) < 1e-9 for p in prices)
