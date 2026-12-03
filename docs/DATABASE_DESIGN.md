# DATABASE_DESIGN.md — Data Model and Data Contracts (Proposed)

> **There is no database in the submission scope.** The engine is a stateless computation service: inputs arrive as files (CLI) or JSON requests (API), and outputs leave the same way. This document therefore specifies the **data contracts**: the input/output schemas, the in-memory domain model and the Rust FFI layout. §5 covers the storage design proposed for 10× scale only. SYSTEM_ARCHITECTURE §9 explains why there is no DB.

---

## 1. Entity relationships

```mermaid
erDiagram
  TERM_SHEET ||--o{ COUPON_STEP : has
  TERM_SHEET ||--o{ AMORTIZATION : has
  TERM_SHEET ||--o{ CALL_EVENT : has
  TERM_SHEET }o--|| CALENDAR : uses
  TERM_SHEET ||--o{ PERIOD : generates
  PERIOD ||--|| CASHFLOW : produces
  MARKET_SNAPSHOT ||--o{ QUOTE : contains
  MARKET_SNAPSHOT ||--o{ CURVE : contains
  QUOTE }o--|| TERM_SHEET : prices
  CURVE ||--o{ CURVE_PILLAR : has
  TRADE }o--|| TERM_SHEET : on
  TERM_SHEET ||--o{ PRICING_RESULT : yields
```

## 2. Input schemas

### 2.1 `termsheets.csv` or `termsheets.json` (one row/object per bond; in CSV, list-valued fields are JSON strings)
Global rules: unknown columns are rejected; every float must be finite; every date must be in 1900-01-01…2200-12-31; list fields hold ≤ 600 entries; strings are ≤ 256 chars; `face_value` ≤ 1e12.
| Column | Type | Req | Constraints / default |
|---|---|---|---|
| `bond_id` | str | ✔ | unique, `^[A-Za-z0-9_.-]{1,64}$` |
| `isin` | str | – | 12 chars if present (checksum validated when present) |
| `currency` | str | ✔ | ISO-4217, e.g. `INR` |
| `face_value` | float | ✔ | > 0 (e.g. 100, 1000, 100000) |
| `issue_date` | date ISO | ✔ | < maturity |
| `maturity_date` | date ISO | ✔ | > issue |
| `coupon_rate` | float | ✔ | decimal (0.0725 = 7.25%); ≥ 0; finite. **freq 0 ⇔ zero-coupon and requires coupon_rate = 0**; coupon_rate > 0 requires freq > 0 |
| `frequency` | int | ✔ | {0,1,2,4,12} |
| `day_count` | enum | ✔ | `THIRTY_360_US, THIRTY_E_360, THIRTY_E_360_ISDA, ACT_360, ACT_365F, ACT_ACT_ISDA, ACT_ACT_ICMA, ACT_365_IN` |
| `bdc` | enum | – | default `FOLLOWING`: `UNADJUSTED, FOLLOWING, MODIFIED_FOLLOWING, PRECEDING, MODIFIED_PRECEDING` |
| `maturity_bdc` | enum | – | default = `bdc` (preset `IN_CORP` ⇒ `PRECEDING`) |
| `calendar` | str | – | calendar id present in holidays file; default `WEEKENDS_ONLY` |
| `eom` | bool | – | default false |
| `stub` | enum | – | default `SHORT_FIRST` |
| `first_coupon_date` | date | – | between issue and maturity |
| `penultimate_coupon_date` | date | – | between first coupon and maturity |
| `settlement_lag` | int | – | business days, default 1 (T+1) |
| `record_days` | int | – | business days before pay date; default 0 (no ex-period) |
| `coupon_steps` | JSON | – | `[{"from":"2027-01-01","rate":0.08}, …]` strictly increasing dates |
| `amortization` | JSON | – | `[{"date":"…","amount":25.0}, …]` sum == face_value (±1e-9) |
| `calls` | JSON | – | `[{"date":"…","price":101.0}, …]` dates within (issue, maturity) |
| `yield_convention` | enum | – | `STREET` (default), `YF_COMPOUND` (see SYSTEM_ARCHITECTURE §3.6) |
| `yield_frequency` | int | – | {1,2,4,12}; default = `frequency`, or 1 for zero-coupon |
| `last_period_simple` | bool | – | default false |
| `preset` | enum | – | `NONE` (default), `IN_GSEC`, `IN_CORP`. Fills unset fields; explicit fields override |

### 2.2 `market.json`
```json
{
  "as_of": "2026-12-04",
  "settlement_date": null,
  "curves": [
    {"curve_id": "INR_GSEC", "type": "PAR_YIELDS",
     "pillars": [{"tenor_years": 0.25, "rate": 0.0655}, {"tenor_years": 1, "rate": 0.0668}],
     "interpolation": "LINEAR_ZERO"}
  ],
  "quotes": [
    {"bond_id": "B0001", "kind": "CLEAN_PRICE", "value": 101.235},
    {"bond_id": "B0002", "kind": "YIELD", "value": 0.0812},
    {"bond_id": "B0003", "kind": "Z_SPREAD", "value": 0.0125, "curve_id": "INR_GSEC"}
  ]
}
```
Curve `type` ∈ `PAR_YIELDS` (to bootstrap), `ZERO_RATES` (continuous) or `DISCOUNT_FACTORS`. Quote `kind` ∈ `CLEAN_PRICE`, `DIRTY_PRICE`, `YIELD`, `Z_SPREAD`. Each bond has at most one quote (duplicates → `E_VALIDATION` for that bond). When `settlement_date` is null, it is derived per bond: roll `as_of` forward to a business day (FOLLOWING) in the bond's calendar, then add `settlement_lag` business days. An explicit `settlement_date` must be a business day. The curve `as_of` is the time origin for curve times (ACT/365F).

### 2.3 `holidays_<id>.csv`
`calendar_id,date` with one row per holiday. A calendar's weekend days and horizon are configured in `calendars.json` (`{"IN_NSE": {"weekend": [5,6], "valid_until": "2030-12-31"}}`). Weekdays are numbered **Mon = 0 … Sun = 6**, and the default weekend is `[5,6]`. A weekend of all 7 days is invalid. Dates past `valid_until` are treated as weekends-only and flagged `W_CALENDAR_HORIZON`. `WEEKENDS_ONLY` is built in.

### 2.4 `trades.csv` (elasticity module only)
`trade_id, bond_id, trade_date, clean_price, quantity, side (BUY|SELL), rating_bucket, tenor_bucket`. Constraints: price > 0, quantity > 0.

## 3. Output schemas

### 3.1 `results.csv` (fixed column order, floats formatted `%.10f`, sorted by input order)
`bond_id, status (OK|ERROR), error_code, error_message, warnings, settlement_date, outstanding_notional, clean_price, dirty_price, accrued_interest, ytm, ytw, z_spread, g_spread, macaulay_duration, modified_duration, convexity, dv01, yield_elasticity, next_coupon_date, prev_coupon_date, backend`

Prices and accrued interest are **per 100 of outstanding notional at settlement**; `outstanding_notional` makes the basis explicit. `-0.0` is normalised to `0.0`. `warnings` holds sorted, semicolon-joined codes.

### 3.2 `cashflows.csv`
`bond_id, period_no, acc_start, acc_end, pay_date, year_fraction, coupon_rate, notional_outstanding, coupon_amount, principal_amount, total_amount, is_stub`

### 3.3 `run_report.json`
Contains `run_id`, `input_sha256`, `output_sha256`, `backend`, `n_bonds`, `n_ok`, `n_error`, `error_counts_by_code`, timings (`load_ms`, `validate_ms`, `price_ms`, `write_ms`), throughput, version info and an environment block (CPU count, Python/Rust versions). Timings live **only** here, so `results.csv` stays deterministic.

### 3.4 `elasticity.json`
One entry per bucket: `{bucket, n, epsilon, se_hc1, ci95_low, ci95_high, r2, sufficient: bool}`.

### 3.5 Error codes (shared by Python, Rust and the API)
`E_VALIDATION, E_CONVENTION, E_SCHEDULE, E_SOLVER_NO_CONVERGENCE, E_MARKET_MISSING_QUOTE, E_MARKET_CURVE, E_SETTLED_AFTER_MATURITY, E_TIMEOUT (API only), E_INTERNAL`

Warning codes (the row stays OK): `W_CALENDAR_HORIZON`, `W_NO_PAR_CURVE`, `W_UNKNOWN_QUOTE_BOND` (run-level), `W_BACKEND_FALLBACK` (row priced by Python because Rust lacks the capability).

## 4. In-memory model

### 4.1 Python (pydantic v2, `frozen=True`, `strict=True`)
`TermSheet`, `CouponStep`, `AmortizationEntry`, `CallEvent`, `Calendar`, `Period`, `Cashflow`, `Quote`, `CurveSpec`, `ZeroCurve`, `MarketSnapshot`, `PricingResult`, `RunReport`. Cross-field validators enforce the constraints in §2.1.

### 4.2 FFI columnar layout (Python → Rust, one call per batch)
| Array | dtype | len |
|---|---|---|
| `issue, maturity, first_cpn, penult_cpn, settle` | int32 (serial day; −1 = none) | n |
| `face, coupon_rate` | f64 | n |
| `freq, day_count, bdc, maturity_bdc, stub, yield_conv, yield_freq, settlement_lag, record_days` | int8/int16 codes | n |
| `eom, last_period_simple` | uint8 | n |
| `calendars_weekend_mask` (bit d = weekday d), `calendars_valid_until` | uint8 / int32 | k |
| `calendar_idx` | int32 → index into `calendars` | n |
| `calendars_offsets, calendars_dates` | int32 CSR | k+1, total |
| `steps_offsets` / `steps_dates` / `steps_rates` | CSR | n+1 / m / m |
| `amort_offsets` / `amort_dates` / `amort_amounts` | CSR | n+1 / … |
| `calls_offsets` / `calls_dates` / `calls_prices` | CSR | n+1 / … |
| `quote_kind` int8, `quote_value` f64, `curve_idx` int32 | | n |

Outputs are pre-allocated f64 arrays (one per result column), plus `status` int8, a `warnings` uint32 bitmask and a parallel error-message list. Every array must be C-contiguous with the exact dtype above. Rust validates lengths, offsets, enum ranges and index bounds before computing (SYSTEM_ARCHITECTURE §4).

### 4.3 Enum code tables
Enum codes are defined **once** in `src/bondpx/models/enums.py`. A generated Rust file (`src/bondpx_core/src/codes.rs`, produced by `scripts/gen_codes.py`) keeps the codes in sync, and a parity test asserts that they match.

## 5. Proposed storage design at 10× scale (not built)
- **Postgres** for reference data: `bonds(bond_id PK, isin UNIQUE, …conventions)`, `coupon_steps(bond_id FK, from_date, rate, PK(bond_id, from_date))`, `calls(...)`, `amortization(...)`, `calendars(calendar_id PK)`, `holidays(calendar_id FK, date, PK(calendar_id, date))`.
- **Parquet on object storage**, partitioned by `as_of`, for market snapshots and results. These are append-only and immutable, which suits determinism: a run is a pure function of `(bond snapshot version, market snapshot id)`.
- **Indexes:** `bonds(isin)`, `trades(bond_id, trade_date)`.
- **Backups:** PITR for Postgres. Object-store versioning for Parquet.
