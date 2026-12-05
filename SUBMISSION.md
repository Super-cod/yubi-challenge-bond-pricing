**Submission Header:** Problem 1 – High-Precision Bond Pricing Engine (`bondpx`)  
**Candidate Name:** Swayam Kapoor  
**Institution & Roll Identifier:** VIT Chennai | 23BCE1692  
**GitHub Repository Link:** https://github.com/Super-cod/yubi-challenge-bond-pricing  
**Target Commit Hash:** a6ec6edb71809d30cb278e7bcc32f4ff3ee7d7eb

## 1. Problem Definition
Price a large bond portfolio deterministically and fast: parse term sheets and market data, build cash-flow schedules under real conventions (day counts, stubs, business days, amortisation, step-ups, calls), convert price ↔ yield, compute risk and price elasticity of demand. Same input, same output; bad rows fail individually, never the whole run.

## 2. Solution Approach with Use Case
Analyst flow:
1. Put `termsheets.csv`, `market.json`, `calendars.json`, `trades.csv` in a folder; run `make run` or `bondpx run --data <dir>`.
2. Get `results.csv` (clean/dirty price, accrued, YTM, YTW, Z/G-spread, durations, convexity, DV01, elasticity), `cashflows.csv`, `elasticity.json`, `run_report.json` (SHA-256 of input/output, timings, error counts).
3. Invalid rows get a coded error (`E_VALIDATION`, …); the rest still price.

**Trade-offs:** Python reference core for testability, Rust for throughput; calls and curves stay in Python (`W_BACKEND_FALLBACK`) instead of duplicating logic. `f64` over `Decimal`: 50–100× faster and bit-comparable across languages; solver tolerance 1e-12 ≪ price tick 1e-4.

## 3. User Interface Design
- **CLI (Typer):** `bondpx run | gen-data | bench | serve`; one-line `error [CODE]: message` on bad input (exit 2), exit 3 on parity failure.
- **REST API (FastAPI):** `/v1/price`, `/v1/yield`, `/v1/analytics`, `/v1/spreads`, `/v1/schedule`, `/v1/batch/price`, `/v1/curves/bootstrap`, `/v1/elasticity/demand`; OpenAPI at `/docs`, RFC 7807 errors, optional API key.

## 4. System Architecture & Technical Approach
Pipeline: load, validate (Pydantic), route by capability to Rust (PyO3 + Rayon, GIL released) or Python, self-parity check, write.
- **Dates:** `int32` serials; calendars with a validity horizon (`W_CALENDAR_HORIZON`).
- **Day counts:** 30/360 US, 30E/360, 30E/360 ISDA, ACT/360, ACT/365F, ACT/ACT ISDA, ACT/ACT ICMA, ACT/365 (IN).
- **Pricing:** dirty = Σ CFᵢ/(1+y/f)^tᵢ. STREET (SIFMA) exponents: first = (E−A)/E, full periods 1, stubs as a fraction of their reference period (E = 360/f for 30/360). `YF_COMPOUND` alternative.
- **Solver:** Newton–Raphson with bracketed Brent fallback.
- **Curves:** par bootstrap (reprices pillars to 1e-10), zero or DF input, linear-zero / log-DF interpolation; Z-spread solved, G/I-spread vs interpolated rates.
- **Callables:** yield-to-call per future call on a truncated schedule; YTW = min.
- **Elasticity:** analytic `−D_mod·y`; empirical `ln Q = a + ε ln P + controls` by OLS, HC1 errors, 95% CI.
- **Data layout:** columnar arrays, one FFI call per batch.

## 5. Invariants, Concurrency & Edge Conditions
**Invariants (tested):** Python ↔ Rust parity ≤ 1e-9 on every Rust-routed sample bond, re-checked on 200 bonds every run; byte-identical `results.csv` across runs; output in input-row order; price strictly decreasing in yield; price ↔ yield round-trip; duration = −(dP/dy)/P by finite difference; YTW ≤ YTM; bootstrap reprices every pillar.
**Concurrency:** Rayon parallel map over immutable inputs, results gathered by index (no shared mutable state); 8-worker API test.
**Edge cases:** short/long first and last stubs, end-of-month, 30/360 across February, zero coupons, mid-period amortisation, ex-coupon, settlement on/after maturity or pre-issue, duplicate quotes, unknown curves, malformed CSV/JSON/FFI buffers, extreme yields. Oracles: QuantLib 1.37 golden tests, Hypothesis properties. **139 tests**, also in the Docker `test` stage.

## 6. Empirical Benchmarks & Performance Metrics
`bondpx bench --repeat 5` on the 1,130 Rust-routed sample bonds (seed 42); one warm-up, mean with 95% t-interval; Rust timing includes marshalling. Environment: 16-core Intel laptop, Windows 11, Python 3.12, Rust 1.99 release build.
- **Python:** 662 ms [635, 689] (1,707 bonds/s); single-bond p50/p95/p99 0.37/1.7/4.3 ms.
- **Rust:** 23.9 ms [17.7, 30.0] (47,335 bonds/s): **27.7× speedup**.
- Full 2,000-bond pipeline about 5 s in the container; `make run` including the Docker build about 64 s.

## 7. Trade-Off Analysis & Scalability Limits
- Two cores cost maintenance; parity tests and generated shared error codes keep them in step.

**At 10× (20,000 bonds):** the bottleneck is the Python fallback path (~43% of rows: calls and curves, ~1.7k bonds/s, single-threaded) and Python-built `cashflows.csv`, not Rust. Remediation: port curve and call analytics to Rust, build cash flows in Rust, stream outputs (Arrow/Parquet), and shard batches across processes; curves are built once and shared read-only.

## 8. AI Assistance Audit Log
**Tools:** Anthropic Claude (Opus) via Claude Code and Google Antigravity (agentic IDE), for planning, coding and review; every AI change was verified by tests, QuantLib or manual review. Full log: `docs/AI_AUDIT_LOG.md` (10 entries). Examples:
1. **Stub pricing:** every period counted as a full compounding step, mispricing stubs by up to 1.4 points. Caught against QuantLib; fixed in both cores with golden tests.
2. **Placeholder data:** Z-spread pricing used a hard-coded `0.068 + spread` yield and some endpoints returned fabricated values. Replaced by the real curve engine; a test forbids the literal.
3. **Amortisation:** outstanding notional deducted amortisation before it was paid, giving a 74% yield for a par bond. Found by inspecting `results.csv`; fixed and regression-tested.
