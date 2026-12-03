# SUBMISSION.md — Problem 1: High-Precision Bond Pricing Engine (`bondpx`)

## 1. Problem & Scope
`bondpx` is a deterministic, high-throughput fixed-income pricing engine handling complex term-sheet conventions, 8 day-count fractions, coupon/amortization schedules, yield/price solving, analytic risk, and price elasticity of demand.

## 2. Architecture
A **Python 3.12** reference implementation (`src/bondpx/`) serves as the source of truth, paired with a **Rust** acceleration core (`src/bondpx_core/` via PyO3 + Rayon). The engine façade (`engine/facade.py`) marshals non-callable batches into C-contiguous NumPy arrays, crosses the FFI boundary once per batch, and routes callable bonds to Python (`W_BACKEND_FALLBACK`). Interfaces: Typer CLI (`bondpx run|gen-data|bench|serve`), Python library, and FastAPI REST API (`/v1/*`, OpenAPI at `/docs`).

## 3. Correctness & Conventions
- **Dates & Calendars:** Proleptic Gregorian `int32` serials (epoch `1970-01-01`); `Mon=0..Sun=6`; `valid_until` horizon flags `W_CALENDAR_HORIZON`.
- **Day Counts:** `THIRTY_360_US`, `THIRTY_E_360`, `THIRTY_E_360_ISDA`, `ACT_360`, `ACT_365F`, `ACT_ACT_ISDA`, `ACT_ACT_ICMA`, and `ACT_365_IN` (`IN_CORP` preset; verify against current SEBI/FIMMDA rules).
- **Numerical Policy:** IEEE-754 `f64` with Newton-Raphson + Brent fallback (`tol=1e-12`), `-0.0` normalized to `0.0`, no fast-math or FMA, deterministic input-order collection.

## 4. Price Elasticity of Demand
Both interpretations are delivered: (a) analytic **price–yield elasticity** (`-D_mod * y`) per bond, and (b) **empirical demand elasticity** (`analytics/elasticity.py`) estimating `ln Q = a + eps * ln P + controls` via NumPy OLS with HC1 robust standard errors and 95% CIs (`sufficient = n >= 30`).

## 5. Verification & Testing
- **Golden Tests:** `QuantLib` 1.37 cross-checks for day counts and fixed-rate bond pricing (`tests/golden/`).
- **Property/Invariant Tests:** Hypothesis suites verifying date round-trips, ACT additivity, price monotonicity in yield, and price–yield round-trips (`tests/property/`).
- **Parity & Determinism:** Python↔Rust parity (`|Δ| <= 1e-9`) across 250 synthetic bonds (`BONDPX_REQUIRE_RUST=1`) and byte-identical `results.csv` SHA-256 across repeated runs (`tests/parity/`, `tests/unit/test_determinism.py`).
- **FFI & API:** Malformed CSR/length FFI rejection (`test_ffi_robustness.py`), RFC 7807 errors, `X-API-Key`, and 8-worker concurrency (`test_concurrency.py`).

## 6. Performance
On 1,733 non-callable synthetic bonds (`bondpx bench`):
- **Python backend:** `946.96 ms` (`1,830.1 bonds/s`)
- **Rust (PyO3 + Rayon) backend:** `32.16 ms` (`53,881.3 bonds/s`) — **`29.44×` speedup**.

## 7. Trade-offs & Future Work
- `f64` chosen over `Decimal` for 50–100× speed and direct Rust parity (tick precision `1e-4` << `1e-12` solver tolerance).
- Callable YTW, par-curve bootstrapping, and Rust curve kernels remain as extensions beyond the Must scope.

## 8. AI Assistance Audit Log
1. **T-203 (`termsheet.py`):** AI implemented `frequency == 0 => coupon_rate == 0` without the reverse check `coupon_rate == 0 => frequency == 0`; caught by `test_invalid_termsheet_constraints` and fixed.
2. **T-304 (`generator.py`):** AI broke out of `_generate_backward` on `prev <= limit` without appending `prev == limit`, falsely marking regular periods as stubs; caught by `test_regular_semiannual_and_zero_coupon` and fixed.
3. **T-403/405 (`calendar.rs`, `schedule.rs`, `batch.rs`):** AI imported `Bdc` instead of generated `BDC` from `codes.rs`; caught by `cargo test` (`E0432`) and fixed.
