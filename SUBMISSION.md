# SUBMISSION.md — Problem 1: High-Precision Bond Pricing Engine (`bondpx`)

## 1. Problem & Scope
`bondpx` is a deterministic, high-throughput fixed-income pricing engine handling complex term-sheet conventions, 8 day-count fractions, coupon/amortization schedules with stubs, yield/price solving, zero-curve pricing and spreads, callable yield-to-worst, analytic risk, and price elasticity of demand.

## 2. Architecture
A **Python 3.12** reference implementation (`src/bondpx/`) is the source of truth, paired with a **Rust** core (`src/bondpx_core/`, PyO3 + Rayon). `engine/backend.py::price_portfolio` routes rows by capability: bullets, zeros, step-ups and amortizers go to Rust in one columnar FFI call; rows needing calls or a curve go to Python (`W_BACKEND_FALLBACK`). Results keep input-row order. Each Rust run re-prices a deterministic 200-bond sample in Python and aborts on any mismatch (self-parity). Interfaces: Typer CLI (`bondpx run|gen-data|bench|serve`), Python library, FastAPI REST API (`/v1/*`, OpenAPI at `/docs`).

## 3. Correctness & Conventions
- **Dates & Calendars:** Proleptic Gregorian `int32` serials; holiday calendars with a `valid_until` horizon (`W_CALENDAR_HORIZON`).
- **Day Counts:** `THIRTY_360_US`, `THIRTY_E_360`, `THIRTY_E_360_ISDA`, `ACT_360`, `ACT_365F`, `ACT_ACT_ISDA`, `ACT_ACT_ICMA`, `ACT_365_IN` (`IN_CORP` preset; verify against current SEBI/FIMMDA rules).
- **Yield conventions:** `STREET` (SIFMA): first exponent (E − A)/E, then one per full period, stubs as a fraction of the reference period (E = 360/f for 30/360); `YF_COMPOUND` uses `k·yf(settle, pay)`.
- **Curves & spreads:** par-yield bootstrap (repricing error ≤ 1e-10), zero or discount-factor input, linear-zero or log-linear-DF interpolation; Z-spread (solved), G-spread (vs par yield) and I-spread (vs zero, same compounding).
- **Callables:** yield-to-call per future call date on a truncated schedule; YTW is the minimum including maturity.
- **Numerical Policy:** IEEE-754 `f64`, Newton-Raphson with Brent fallback (`tol=1e-12`), no fast-math, deterministic output order.

## 4. Price Elasticity of Demand
Both interpretations: (a) analytic **price–yield elasticity** (`-D_mod · y`) per bond; (b) **empirical demand elasticity** (`analytics/elasticity.py`) estimating `ln Q = a + ε ln P + controls` by OLS with HC1 robust standard errors and 95% CIs (`sufficient = n ≥ 30`).

## 5. Verification & Testing
- **Golden (QuantLib 1.37):** day counts, regular bonds, short-first/short-last stubs (in, before and after the stub), `YF_COMPOUND`, and zeros (`tests/golden/`).
- **Property tests (Hypothesis):** date round-trips, ACT additivity, price monotonic in yield, price↔yield round-trips.
- **Analytics:** bootstrap reprices every par pillar; Z-spread round-trips; YTW = YTM without calls, < YTM for premium bonds called at par; modified duration equals `-(dP/dy)/P` by finite difference.
- **Parity & determinism:** Python↔Rust `|Δ| ≤ 1e-9` on all 1,130 Rust-routed sample bonds; whole-pipeline agreement; byte-identical `results.csv` SHA-256 across runs.
- **Robustness:** malformed FFI buffers, RFC 7807 errors, malformed curve/market payloads (422, not 500), API key, 8-worker concurrency. **139 tests** pass locally and in the Docker `test` stage with `BONDPX_REQUIRE_RUST=1`.

## 6. Performance
`bondpx bench --repeat 5` on the 1,130 Rust-routed bonds; one warm-up, then 5 timed runs. Rust timings include marshalling. Mean with 95% t-interval, 16-core Intel laptop:
- **Python:** 662 ms [635, 689] (1,707 bonds/s); single-bond p50/p95/p99 latency 0.37/1.7/4.3 ms.
- **Rust (PyO3 + Rayon):** 23.9 ms [17.7, 30.0] (47,335 bonds/s) — **27.7× mean speedup**.

The full 2,000-bond `make run` finishes in about 5 s inside the container.

## 7. Trade-offs & Future Work
- `f64` over `Decimal`: 50–100× faster and direct Rust parity; tick precision `1e-4` ≫ solver tolerance.
- Curve and call analytics run only in the Python core; porting them to Rust would remove the fallback.
- YTW is a deterministic call-schedule measure, not an option-adjusted (OAS) value.

## 8. AI Assistance Audit Log
Full log: `docs/AI_AUDIT_LOG.md`. Highlights:
1. **Stub pricing (`pricer.py`/`pricer.rs`):** AI counted every period as a whole compounding step, mispricing stub bonds by up to 1.4 points. Caught by a QuantLib `ActualActual(ISMA)` comparison; fixed in both cores and pinned by golden tests.
2. **Placeholder market data:** AI-written Z-spread pricing used a hard-coded `0.068 + spread` base yield, and several API endpoints returned fabricated values (spreads, YTW, effective duration). Caught in code review and replaced with the real curve engine. A hygiene test now forbids the literal.
3. **ICMA zero coupons:** the zero-coupon path treated the bond's whole life as one ICMA reference year (16 years became about 0.6). It was exposed when curve-consistent Z-spread prices left the yield solver without a root, and is fixed in both cores.
4. **T-203 (`termsheet.py`):** a one-way `frequency == 0 ⇒ coupon_rate == 0` check, caught by `test_invalid_termsheet_constraints`.
