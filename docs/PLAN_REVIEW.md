# PLAN_REVIEW.md — Strict review of plan v1 (2026-12-03)

The v1 planning documents were reviewed as if written by another engineer. Each finding below lists its category and severity (**H**igh = would break the submission or produce wrong numbers, **M**edium = likely bug or lost marks, **L**ow = polish) and where it was fixed. All fixes have been applied to the docs; no code exists yet.

| ID | Category | Sev | Finding | Fix (where) |
|---|---|---|---|---|
| F-01 | Execution order | H | Rust (Phase 4) was scheduled before any end-to-end product existed. A slipping Rust port would leave nothing runnable, and the M-task load (~48 h) nearly filled the ~50 usable hours | Walking skeleton: a Python-only `make run` by Fri night, Rust as an accelerator, capacity check, cut line moved to Sat 21:00 (IMPLEMENTATION_PLAN §0) |
| F-02 | Missing task / hidden dependency | H | No environment setup. Rust on Windows needs the MSVC linker; Git Bash has no `make`; Docker needs WSL2 | New **T-000** |
| F-03 | Hidden dependency | H | The engine façade (T-503) depended on Rust backend selection (T-413), so nothing worked until Rust was done | Inverted: T-503 creates a Python-only backend registry; T-413 registers Rust later. Capability routing added |
| F-04 | Architecture / build | H | The Docker builder was `rust:*-bookworm` + apt `python3.12`, but bookworm ships only Python 3.11. The build would fail | Builder = `python:3.12-slim-bookworm` + rustup driven by `rust-toolchain.toml`; `--compatibility off` (DEPLOYMENT_PLAN §2, T-103) |
| F-05 | Build | M | `abi3` with rust-numpy is poorly supported. `extension-module` enabled by default breaks `cargo test` linking | Dropped abi3; `extension-module` only in maturin config; `PYO3_PYTHON` in the test stage (T-101, T-102) |
| F-06 | Edge case (ops) | M | Non-root container writing to a host volume → permission denied or foreign-owned files | `make run` passes `--user $(id -u):$(id -g)`; `/app/out` owned by a fixed UID; `run-nomount` fallback (T-104, T-602) |
| F-07 | Execution order | M | Elasticity (T-317) was S, but the M task T-505 depended on it | Covered by F-16 |
| F-08 | Correctness / edge cases | H | Settlement boundary rules were undefined: settle on a coupon date, inclusive vs exclusive ex-date, as_of on a holiday. "Clamp" pre-issue settlement produced `w > 1` | Exact rules in SYSTEM_ARCHITECTURE §3.6 and T-306; pre-issue rejected; boundary tests (T-703, I-P8) |
| F-09 | Correctness / testing | **H** | The plan compared "street convention" prices with QuantLib at 1e-8. QuantLib uses year-fraction exponents, so they differ for ACT/365F, ACT/360 etc. Golden tests would have failed on correct code (or been "fixed" into wrong code) | Two explicit conventions, STREET and YF_COMPOUND (+ `yield_frequency`); golden tests compare like with like; I-P9 (SYSTEM_ARCHITECTURE §3.6, T-307, T-701) |
| F-10 | Correctness | M | The quoting basis for amortising bonds was undefined (per 100 original face vs outstanding) | Per 100 of outstanding notional; `outstanding_notional` output column |
| F-11 | Hidden dependency | M | The data generator (T-207) needed "quotes near fair value", which implies the pricer, but the pricer is built later (and using it would make the data circular) | Quotes come from independent draws or a crude approximation (T-207) |
| F-12 | Ambiguity | M | "freq 0 with coupon > 0 → treated as discount" was a silent reinterpretation | Now a validation error (T-203, DATABASE_DESIGN §2.1) |
| F-13 | Edge case | M | Holiday calendars beyond their horizon (e.g. a 2055 maturity) were silently treated as complete | `valid_until` + `W_CALENDAR_HORIZON` warning column |
| F-14 | Inconsistency | M | Weekday numbering was unspecified (Python Mon=0 vs Rust epoch arithmetic vs API `[5,6]`) | Mon = 0 … Sun = 6 everywhere; Rust formula specified |
| F-15 | Gap | L | The architecture diagram promised JSON term sheets; the loader only read CSV | JSON term-sheet loader (T-205) |
| F-16 | Priority inconsistency | M | FR-7 (elasticity) is in the problem statement, yet the estimator was only S | T-317 promoted to M, with an honesty note on causality (A10) |
| F-17 | Incomplete testing | H | Parity tests *skipped* when the Rust core was missing, so CI could go green without ever testing Rust | `BONDPX_REQUIRE_RUST=1` makes it a failure in CI and Docker; enum-coverage assertion (T-108, T-704) |
| F-18 | Architecture inconsistency | M | "Every layer exists in both languages" contradicted Python-only bootstrapping and elasticity; the cut line left callables or curves unpriceable in Rust batches | Python-only components stated explicitly; capability routing + `W_BACKEND_FALLBACK` |
| F-19 | Correctness | M | Curve discounting had no time origin (as_of vs settlement); G-spread was undefined for non-par curves | Discount to settlement via `DF(t_i)/DF(t_s)`; G-spread only for PAR_YIELDS (T-314, T-315) |
| F-20 | Flaky test / determinism | M | Requiring equal Newton iteration counts across languages is flaky (libm ulps); a `-0.0` vs `0.0` output would break byte determinism | ±1 iteration tolerance; `-0.0` normalised (T-408, T-206) |
| F-21 | Security / robustness | H | The public FFI function trusted CSR offsets and indices; bad input could panic or abort the interpreter | Full input validation before compute, contiguity checks, `catch_unwind`, new **T-709** FFI robustness tests |
| F-22 | Concurrency | M | CPU-bound `async` handlers would block the event loop; there were no concurrency tests (SUBMISSION §5 explicitly asks about concurrency) | Sync handlers in the threadpool, a lower Python batch cap, timeout, new **T-710** |
| F-23 | Security | M | The body limit relied on `Content-Length` (bypassed with chunked encoding); no list/string caps (a CPU or memory DoS via one term sheet); request-id log injection | Streamed-body limit, caps, schedule length cap, request-id sanitising (T-506, T-601) |
| F-24 | Security / supply chain | M | Public repo with no secret scanning; Python deps installed without hashes | New **T-604**: gitleaks, `--require-hashes`, `--frozen/--locked`, pinned Actions |
| F-25 | Testing | M | No QuantLib convention mapping; `ACT_365_IN` has no QuantLib equivalent, so its "golden" values had no source | Mapping table + hand-computed cases (T-701) |
| F-26 | Edge cases | M | The adversarial list missed the settlement boundaries, holiday PRECEDING maturity, amortisation off-schedule, BOM/CRLF, unknown columns and more | Expanded T-703 |
| F-27 | Testing (mandate NM-4) | M | Nothing proved the absence of lookup tables or hard-coded answers | New **T-711**: AST scan, no-network test, out-of-sample e2e run |
| F-28 | Quant depth | L | Benchmarks would report a kernel speedup while hiding the Python marshalling cost; no confidence intervals | Per-phase timing breakdown, mean ± 95% CI, dedicated benchmark seed (T-801) |
| F-29 | Submission risk | M | Placeholders or numbers in SUBMISSION.md could ship unfilled or unverified; the word-count method is ambiguous | `--final` check mode; ≤ 760-word target (T-1003, T-1006) |

## Remaining known limitations (accepted, documented)
- No rate limiting (belongs to the gateway).
- No OAS/stochastic callable valuation, FRNs or inflation-linked bonds.
- The `IN_CORP` / `IN_GSEC` presets must be checked against current SEBI/RBI rules (Q2).
- Cold-build time is unproven until T-103 runs.
