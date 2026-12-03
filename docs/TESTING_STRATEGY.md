# TESTING_STRATEGY.md (Proposed)

Correctness and invariants make up 35% of the score, so tests are the main evidence for that pillar. Every claim in SUBMISSION.md must point to a test or a generated report.

## 1. Test layers

| Layer | Tool | Location | What it covers | When it runs |
|---|---|---|---|---|
| Unit (Python) | pytest | `tests/unit/` | each function in isolation, table-driven | every task |
| Unit (Rust) | `cargo test` | `src/bondpx_core/src/*.rs` `#[cfg(test)]` | mirrors the Python unit tables | every Rust task |
| Golden | pytest + JSON fixtures (built offline with QuantLib and published ISDA examples) | `tests/golden/` | numerical correctness vs an independent implementation | after T-303…T-310 |
| Property | hypothesis | `tests/property/` | mathematical laws over random inputs | after Phase 3 |
| Invariant | pytest | `tests/invariants/` | system guarantees (§3) on 10k+ generated bonds | after Phase 3, again after Phase 4 |
| Parity | pytest | `tests/parity/` | Python vs Rust (§4) | after every Phase 4 task |
| Determinism | pytest | `tests/invariants/test_determinism.py` | byte-identical outputs | after T-411, T-505 |
| Adversarial | pytest | `tests/invariants/test_adversarial.py` | hostile/edge inputs | after T-505 |
| API | pytest + httpx TestClient | `tests/api/` | contract and error model | after T-507/T-509 |
| End-to-end | subprocess + CI shell | `tests/e2e/`, CI job | `bondpx run` and `make run` < 180 s | after T-505, T-901 |
| Performance | `bondpx bench` (marker `perf`, opt-in) | `tests/perf/`, `benchmarks/` | throughput, latency, scaling | Phase 8 |
| Security | pip-audit, cargo audit, API limit tests | CI + `tests/api/` | dependency vulnerabilities, 401/413 | Phase 6 |
| Docs | pytest | `tests/unit/test_submission_doc.py` | SUBMISSION.md ≤ 800 words, all headings present | Phase 10 |

**Not applicable:** front-end tests (there's no front end beyond Swagger) and database tests (no DB; data-contract tests in `test_loaders.py` and `test_writers.py` take their place).

## 2. Tolerances

| Quantity | Golden (vs QuantLib) | Python↔Rust parity | Round trip |
|---|---|---|---|
| Dates, schedules, day counts (integers) | exact | exact | — |
| Year fractions | 1e-14 | exact or ≤ 1e-15 | — |
| Cash-flow amounts | 1e-10 | 1e-12 | — |
| Price per 100 | 1e-8 (YF_COMPOUND vs QuantLib; STREET only where the definitions coincide, plus hand-worked cases) | 1e-9 | price→y→price 1e-10 |
| Yield | 1e-8 | 1e-10 | y→price→y 1e-10 |
| Durations, convexity | 1e-7 | 1e-9 | — |
| Bootstrapped zero rates | 1e-6 (different interpolation conventions, documented) | 1e-12 | par reprice 1e-10 |

## 3. System invariants (each is an explicit test)

**Schedule (I-S)**
- I-S1: accrual dates are strictly increasing; the first `acc_start` = issue (or settle-independent first accrual); the last `acc_end` = maturity (unadjusted).
- I-S2: payment date = BDC-adjusted accrual end; every payment date is a business day unless UNADJUSTED.
- I-S3: the number of regular periods matches the term-sheet arithmetic; at most one stub at each end.
- I-S4: with EOM and a month-end maturity, all unadjusted dates are month-ends.
- I-S5: periods are contiguous (`acc_end[i] = acc_start[i+1]`).

**Cash flows (I-C)**
- I-C1: Σ principal = face_value (1e-9).
- I-C2: coupon ≥ 0; outstanding notional is non-increasing.
- I-C3: on a regular ICMA period, coupon = face × rate / f exactly.

**Pricing (I-P)**
- I-P1: dirty = clean + accrued (1e-12).
- I-P2: accrued = 0 on coupon dates; accrued ∈ [0, coupon] outside the ex-coupon window and < 0 inside it.
- I-P3: within a period at constant yield, dirty price evolves continuously (no jumps except at coupon/ex-dates).
- I-P4: price is strictly decreasing in yield (option-free), and price→yield→price round-trips.
- I-P5: par bond: on a coupon date with yield = coupon, clean = 100 (ICMA/regular).
- I-P6: YTW ≤ YTM, and YTW = YTM when there are no calls.
- I-P7: the price is finite and > 0 for all OK rows; there is never NaN in an OK row.

**Risk (I-R)**
- I-R1: zero-coupon Macaulay duration = time to maturity.
- I-R2: convexity > 0 for option-free bonds; modified duration > 0.
- I-R3: the first-order price change ≈ −D_mod·P·Δy, with error bounded by ½·C·P·Δy² + O(Δy³) for Δy = 1 bp.

- I-P8 (settlement boundaries, added in review): a coupon on the settle date goes to the seller (accrued 0, flow excluded); ex-coupon is inclusive at the ex-date; settle < issue → `E_VALIDATION`; prices are per 100 outstanding for amortising bonds.
- I-P9 (convention consistency): STREET = YF_COMPOUND exactly when every period has k·yf = 1 (ICMA regular).

**System (I-X)**
- I-X1: determinism. The same input gives the same `results.csv` SHA-256 across runs, across Rust thread counts and regardless of input order (per bond).
- I-X2: isolation. An invalid row never changes another row's result.
- I-X3: the batch result count equals the input count; the order is preserved.
- I-X4: no network access during `bondpx run` (the test runs with sockets disabled via a monkeypatch).
- I-X5 (concurrency): N parallel API requests return results identical to sequential runs, and `/health` stays responsive during heavy batches (T-710).
- I-X6 (FFI robustness): no malformed array input can abort the process; every case raises an exception or returns a per-row error (T-709).
- I-X7 (capability routing): mixed batches routed across backends preserve input order, and each row's `backend` column is correct.
- I-X8 (no answer leakage): nothing in `src/` references `tests/` or the fixtures (T-711).

## 3a. Test determinism rules (added in review)
- Hypothesis uses the `ci` profile in CI (`derandomize=True`), so a failure reproduces exactly.
- Statistical tests (elasticity calibration) use fixed seed lists.
- Every test has a 60 s timeout (`pytest-timeout`); solver tests can't hang.
- `BONDPX_REQUIRE_RUST=1` in CI and Docker turns "Rust missing → skip" into a failure.
- Seed ranges never overlap: sample data 42, tests 1–9, out-of-sample eval 1000–1009, golden fixtures 2000–2009, benchmarks 3000.

## 4. Parity protocol
`tests/parity/test_parity.py` generates 5 seeds × 4,000 bonds = 20k bonds and runs them through both backends at the same settlement dates and the same quotes. It asserts equal status codes and per-column tolerances (§2), and prints the max abs diff per column, which goes into SUBMISSION §6.

## 5. What to run after each major task

| After | Run |
|---|---|
| any Phase 1/2 task | `uv run pytest tests/unit -q` |
| T-303…T-317 | unit + golden + property for that module, then `pytest -m "invariant"` |
| any Phase 4 task | `cargo test`, `maturin develop --release`, `pytest tests/parity -q` |
| T-411/T-412 | + `pytest tests/invariants/test_determinism.py` |
| Phase 5 | `pytest tests/api tests/e2e` |
| Phase 8 | `bondpx bench`, then the full suite (optimisations must not break parity) |
| Phase 9 | `make test`, `make run` cold timing |
| Before freeze | full CI, `docker build --no-cache`, `make run`, word-count test |

## 6. Coverage targets
Python line coverage ≥ 90% on `src/bondpx` (excluding `bench/`), via `pytest-cov --cov-fail-under=90`. `[tool.coverage.paths]` maps the installed site-packages path back to `src/`, so coverage is correct when Docker tests the installed wheel. Every public Rust function has at least one unit test plus parity coverage.

## 7. Out-of-sample and stress (NM-4)
- Evaluation-style data comes from seeds the engine has never seen (tests use seeds 1000–1009; the committed sample uses seed 42).
- The stress test is `bondpx gen-data --count 1000000`, then `bondpx run`, which must complete without errors in memory < 2 GB. It is marked `perf`.
- There are no lookup tables and no hard-coded answers. Golden fixtures are used only by tests, never imported by `src/`. A test asserts that `src/` never references `tests/` or the `fixtures` path.

## 8. Acceptance definition ("done" for the project)
All M tasks are complete. The CI jobs (lint, test, e2e, audit) are green. Coverage is ≥ 90%. Parity and determinism pass. `make run` finishes cold in under 150 s. SUBMISSION.md is ≤ 800 words and its numbers match `benchmarks/report.json`.
