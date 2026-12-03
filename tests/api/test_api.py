"""API tests for health, pricing, batch, auth, RFC 7807 errors, and limits (T-706)."""

import pytest
from fastapi.testclient import TestClient

from bondpx.api.app import create_app


@pytest.mark.api
def test_health_version_conventions_and_request_id() -> None:
    client = TestClient(create_app())
    r = client.get("/health", headers={"X-Request-ID": "req-123"})
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}
    assert r.headers["X-Request-ID"] == "req-123"

    # Log-injection attempt in X-Request-ID must be replaced
    r_bad = client.get("/health", headers={"X-Request-ID": "bad\nreq"})
    assert r_bad.headers["X-Request-ID"] != "bad\nreq"

    assert client.get("/v1/version").status_code == 200
    assert client.get("/v1/conventions").status_code == 200


@pytest.mark.api
def test_price_yield_analytics_and_auth(monkeypatch: pytest.MonkeyPatch) -> None:
    client = TestClient(create_app())
    ts = {
        "bond_id": "B1",
        "currency": "INR",
        "face_value": 100.0,
        "issue_date": "2024-01-15",
        "maturity_date": "2029-01-15",
        "coupon_rate": 0.08,
        "frequency": 2,
        "day_count": "ACT_ACT_ICMA",
    }
    p_res = client.post(
        "/v1/price",
        json={"termsheet": ts, "settlement_date": "2025-01-15", "yield": 0.08},
    )
    assert p_res.status_code == 200
    assert p_res.json()["clean_price"] == pytest.approx(100.0, abs=1e-9)

    y_res = client.post(
        "/v1/yield",
        json={
            "termsheet": ts,
            "settlement_date": "2025-01-15",
            "price": 100.0,
            "price_type": "CLEAN",
        },
    )
    assert y_res.status_code == 200
    assert y_res.json()["ytm"] == pytest.approx(0.08, abs=1e-9)

    monkeypatch.setenv("BONDPX_API_KEY", "secret-key")
    unauth = client.get("/v1/version")
    assert unauth.status_code == 401
    assert unauth.headers["content-type"].startswith("application/problem+json")
    auth = client.get("/v1/version", headers={"X-API-Key": "secret-key"})
    assert auth.status_code == 200
