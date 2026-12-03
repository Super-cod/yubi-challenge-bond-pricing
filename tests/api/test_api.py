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


_TS = {
    "bond_id": "B2",
    "currency": "INR",
    "face_value": 100.0,
    "issue_date": "2024-01-15",
    "maturity_date": "2034-01-15",
    "coupon_rate": 0.08,
    "frequency": 2,
    "day_count": "ACT_ACT_ICMA",
}
_CURVE = {
    "curve_id": "GSEC",
    "type": "PAR_YIELDS",
    "as_of": "2026-12-04",
    "pillars": [
        {"tenor_years": t, "rate": r}
        for t, r in [(0.25, 0.064), (1, 0.066), (3, 0.069), (5, 0.071), (10, 0.0725)]
    ],
}


@pytest.mark.api
def test_curve_pricing_spreads_and_effective_duration_are_real() -> None:
    client = TestClient(create_app())
    base = {"termsheet": _TS, "settlement_date": "2026-12-07", "curve": _CURVE}
    p0 = client.post("/v1/price", json=base).json()
    p1 = client.post("/v1/price", json={**base, "z_spread": 0.01}).json()
    assert p1["dirty_price"] < p0["dirty_price"]  # wider spread, lower price

    s = client.post(
        "/v1/spreads",
        json={**base, "price": p1["clean_price"], "price_type": "CLEAN"},
    )
    assert s.status_code == 200
    assert s.json()["z_spread"] == pytest.approx(0.01, abs=1e-9)
    assert s.json()["g_spread"] > 0.0

    a = client.post("/v1/analytics", json={**base, "z_spread": 0.01}).json()
    # Effective duration under a curve shift is close to, but not equal to, modified duration.
    assert a["effective_duration"] == pytest.approx(a["modified_duration"], rel=0.1)
    assert a["effective_duration"] != a["modified_duration"]
    assert a["effective_convexity"] > 0.0


@pytest.mark.api
def test_yield_reports_calls_and_solver_details() -> None:
    client = TestClient(create_app())
    ts = {**_TS, "calls": [{"date": "2029-01-15", "price": 100.0}]}
    r = client.post(
        "/v1/yield",
        json={"termsheet": ts, "settlement_date": "2026-12-07", "price": 110.0},
    ).json()
    assert r["method"] in ("NEWTON", "BRENT")
    assert r["iterations"] >= 1
    assert [c["date"] for c in r["yield_to_calls"]] == ["2029-01-15"]
    assert r["ytw"] == r["yield_to_calls"][0]["yield"] < r["ytm"]  # premium bond: call is worst


@pytest.mark.api
def test_bootstrap_reprices_par_and_bad_inputs_are_422() -> None:
    client = TestClient(create_app())
    spec = {k: v for k, v in _CURVE.items() if k != "as_of"}
    r = client.post("/v1/curves/bootstrap", json=spec)
    assert r.status_code == 200
    assert r.json()["max_reprice_error"] <= 1e-10

    bad_curve = client.post(
        "/v1/price",
        json={"termsheet": _TS, "settlement_date": "2026-12-07", "curve": {"curve_id": "X"}},
    )
    assert bad_curve.status_code == 422
    assert bad_curve.json()["code"] == "E_VALIDATION"

    bad_market = client.post(
        "/v1/batch/price",
        json={"termsheets": [_TS], "market": {"quotes": []}},
    )
    assert bad_market.status_code == 422
