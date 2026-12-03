# API_SPECIFICATION.md — `bondpx` REST API v1 (Proposed)

- Framework: FastAPI + pydantic v2, served by uvicorn. Base path: `/v1`. Content type: `application/json`.
- Errors: RFC 7807 `application/problem+json`, shaped as `{type, title, status, detail, code, errors?: [{loc, msg}]}`. `code` uses the shared error codes (DATABASE_DESIGN §3.5).
- Auth: none by default. If the env var `BONDPX_API_KEY` is set, every `/v1/*` route requires the header `X-API-Key` (constant-time compare); otherwise the route returns 401.
- Limits: body ≤ `BONDPX_MAX_BODY_MB` (default 50), enforced on the streamed body including chunked requests. Batch ≤ `BONDPX_MAX_BATCH` (default 100,000) bonds, or ≤ 10,000 when `backend=python`; otherwise 413. List and string caps per DATABASE_DESIGN §2.1 apply; violations return 422.
- Timeout: compute is capped at `BONDPX_REQUEST_TIMEOUT_S` (default 30) and returns 503 `E_TIMEOUT`.
- Concurrency: CPU-bound handlers are sync and run in the threadpool; the engine is stateless. uvicorn runs with `--limit-concurrency 64`.
- `/health`, `/docs` and `/openapi.json` are always public. No CORS headers are sent (same-origin only). There is no rate limiting; in production that belongs to the gateway.
- Calendars in requests: `{"<id>": {"weekend":[5,6], "holidays":["YYYY-MM-DD",…], "valid_until":"YYYY-MM-DD"|null}}` with weekdays numbered **Mon = 0 … Sun = 6**.
- Prices in requests and responses are per 100 of outstanding notional at settlement.
- All numbers are JSON floats. Rates are decimals (0.0725 = 7.25%). Prices are per 100 face. Dates use ISO `YYYY-MM-DD`.
- Every response carries an `X-Request-ID` header. It echoes the incoming value only if that matches `^[A-Za-z0-9-]{1,64}$`; otherwise a generated value is used. It is never included in the computed result body.
- Status codes used: 200, 401, 413, 422, 503 (`E_TIMEOUT`), 500 (`E_INTERNAL`, no stack trace).
- The `backend` query parameter is `rust` (default if available) or `python`.

The `TermSheet` object uses exactly the fields of DATABASE_DESIGN §2.1, with list fields as real JSON arrays.

---

## Endpoints

| # | Method & path | Purpose |
|---|---|---|
| 1 | `GET /health` | Liveness |
| 2 | `GET /v1/version` | Versions and backend availability |
| 3 | `GET /v1/conventions` | Supported enums |
| 4 | `POST /v1/schedule` | Cash-flow schedule for one bond |
| 5 | `POST /v1/price` | Price one bond from yield / curve+spread |
| 6 | `POST /v1/yield` | Yield (YTM/YTW) from price |
| 7 | `POST /v1/analytics` | Full risk set for one bond |
| 8 | `POST /v1/spreads` | Z / G / I spread vs a curve |
| 9 | `POST /v1/batch/price` | Batch pricing (the throughput path) |
| 10 | `POST /v1/curves/bootstrap` | Zero curve from par yields |
| 11 | `POST /v1/elasticity/demand` | Empirical demand elasticity from trades |

### 1. `GET /health`
200 → `{"status":"ok"}`

### 2. `GET /v1/version`
200 → `{"bondpx":"0.1.0","python":"3.12.x","rust_core":"0.1.0"|null,"backends":["python","rust"]}`

### 3. `GET /v1/conventions`
200 → `{"day_count":[...],"bdc":[...],"stub":[...],"frequency":[0,1,2,4,12],"yield_convention":[...],"preset":[...]}`

### 4. `POST /v1/schedule`
Request:
```json
{"termsheet": {"bond_id":"B1","currency":"INR","face_value":100,"issue_date":"2024-01-15","maturity_date":"2029-01-15","coupon_rate":0.0725,"frequency":2,"day_count":"THIRTY_360_US"},
 "calendars": {"IN_NSE": {"weekend":[5,6], "holidays":["2026-01-26"]}}}
```
200:
```json
{"bond_id":"B1","periods":[{"period_no":1,"acc_start":"2024-01-15","acc_end":"2024-07-15","pay_date":"2024-07-15","year_fraction":0.5,"coupon_rate":0.0725,"notional_outstanding":100.0,"coupon_amount":3.625,"principal_amount":0.0,"total_amount":3.625,"is_stub":false}]}
```
Errors: 422 `E_VALIDATION`, 422 `E_SCHEDULE`.

### 5. `POST /v1/price`
Request: `{"termsheet":{…}, "settlement_date":"2026-12-07", "yield": 0.0801}` **or** `{"termsheet":{…}, "settlement_date":"…", "curve":{CurveSpec}, "z_spread":0.012}`. Exactly one pricing input must be supplied, otherwise 422.
200: `{"bond_id","settlement_date","clean_price","dirty_price","accrued_interest","prev_coupon_date","next_coupon_date","backend"}`
Errors: 422 `E_VALIDATION`, 422 `E_SETTLED_AFTER_MATURITY`.

### 6. `POST /v1/yield`
Request: `{"termsheet":{…}, "settlement_date":"…", "price":101.23, "price_type":"CLEAN"|"DIRTY"}`
200: `{"bond_id","ytm","ytw","ytw_date","yield_to_calls":[{"date","yield"}],"iterations","method":"NEWTON"|"BRENT"}`
Errors: 422 `E_SOLVER_NO_CONVERGENCE` (includes last bracket and residual in `detail`).

### 7. `POST /v1/analytics`
Request: same as `/v1/price` (yield or curve input).
200: `{"clean_price","dirty_price","accrued_interest","ytm","macaulay_duration","modified_duration","convexity","dv01","yield_elasticity","effective_duration","effective_convexity"}`

### 8. `POST /v1/spreads`
Request: `{"termsheet":{…},"settlement_date":"…","price":…,"price_type":"CLEAN","curve":{CurveSpec}}`
200: `{"z_spread","g_spread","i_spread","curve_id"}`
Errors: 422 `E_MARKET_CURVE`.

### 9. `POST /v1/batch/price`
Request:
```json
{"termsheets":[{…},{…}], "market": {MarketSnapshot as DATABASE_DESIGN §2.2}, "calendars": {…},
 "outputs":["analytics","spreads"], "include_cashflows": false}
```
200: `{"run_id","n_bonds","n_ok","n_error","results":[PricingResult …]}`. Results are in input order, and per-bond failures appear as `status:"ERROR"` rows (HTTP stays 200). The body never contains timings. Timings go in the response header `Server-Timing: price;dur=…`.
Errors: 413 batch too large; 422 when the payload is malformed as a whole.

### 10. `POST /v1/curves/bootstrap`
Request: `{CurveSpec with type PAR_YIELDS}`
200: `{"curve_id","pillars":[{"t","zero_rate","discount_factor"}],"max_reprice_error"}`

### 11. `POST /v1/elasticity/demand`
Request: `{"trades":[{trade_id,bond_id,trade_date,clean_price,quantity,side,rating_bucket,tenor_bucket}], "group_by":["rating_bucket"]}`
200: `{"buckets":[{"bucket","n","epsilon","se_hc1","ci95_low","ci95_high","r2","sufficient"}]}`

---

## Library API (Python, used by CLI and REST)
```python
from bondpx import Engine
eng = Engine(backend="rust")                    # falls back to python with a warning if core missing
eng.schedule(ts, calendars) -> list[Period]
eng.price_from_yield(ts, settle, y) -> PriceResult
eng.yield_from_price(ts, settle, price, price_type="CLEAN") -> YieldResult
eng.analytics(ts, settle, y=None, curve=None, z=0.0) -> Analytics
eng.spreads(ts, settle, price, curve) -> Spreads
eng.price_batch(termsheets, market, calendars) -> BatchResult
```

## Rust FFI surface (`bondpx._core`)
`version() -> str`, `schedule(...)`, `price_from_yield(...)`, `yield_from_price(...)`, `analytics(...)`, `price_batch(cols: dict[str, np.ndarray], ...) -> dict[str, np.ndarray]`. All functions are pure and release the GIL.
