# PROJECT_ANALYSIS.md — Yubi Campus Challenge, Problem 1: High-Precision Bond Pricing Engine

> Status: **planning only**. No source code exists yet. Everything below labelled *Proposed* is a plan; everything labelled *Existing* was verified on disk on 2026-12-03.

---

## 1. What exists today (verified)

| Item | Location | State |
|---|---|---|
| Assignment brief | `C:\Users\swaya\Downloads\VIT X Yubi Assignment  (1).pdf` | 4 pages: problem statements, submission protocol, repo schema, mandates, SUBMISSION.md template, scoring |
| Project directory | `C:\Users\swaya\yubi-challenge-bond-pricing\` | Created for these planning docs only (`docs/`). No git repo, no code, no data |
| Existing code / APIs / DBs / integrations | — | **None.** A search of the home directory found no Yubi-related project |

**Conclusion:** this is a greenfield build. No bugs, technical debt, or legacy architecture to inherit. The "requirements" are the PDF.

---

## 2. Decisions already made by the user

| Decision | Value | Source |
|---|---|---|
| Problem statement | **P1 – High-Precision Bond Pricing Engine** | User answer, 2026-12-03 |
| Stack | **Python + Rust core** (Python orchestration/API/reference implementation; Rust hot path via PyO3) | User answer, 2026-12-03 |

---

## 3. Requirements extracted from the PDF (verbatim intent → engineering requirement)

### 3.1 Functional (Problem 1 statement)
"Construct a deterministic, high-throughput bond pricing engine that handles market data, complex term-sheet conventions, day-count fractions, cash-flow schedules, price elasticity of demand."

| ID | PDF phrase | Engineering requirement |
|---|---|---|
| FR-1 | deterministic | Same input ⇒ byte-identical output across runs; no wall-clock, randomness, or order-dependent parallel reductions in results |
| FR-2 | high-throughput | Batch pricing of thousands–millions of bonds; measured throughput + latency percentiles |
| FR-3 | market data | Ingest yields/prices, benchmark (G-sec) curves, holiday calendars; build/interpolate curves; compute spreads |
| FR-4 | complex term-sheet conventions | Coupon frequency, settlement lag, business-day conventions, holiday calendars, end-of-month rule, stub periods, step-up coupons, amortisation, call schedules, record-date / ex-coupon |
| FR-5 | day-count fractions | 30/360 variants, ACT/360, ACT/365F, ACT/ACT ISDA, ACT/ACT ICMA (+ Indian corporate-bond convention, see Q2) |
| FR-6 | cash-flow schedules | Generate adjusted/unadjusted coupon & principal dates and amounts |
| FR-7 | price elasticity of demand | **Ambiguous — see Q1.** Plan delivers (a) price–yield elasticity & risk measures (must) and (b) an empirical demand-elasticity estimator from trade/quote data (should) |

### 3.2 Non-negotiable mandates (PDF p.2)
| ID | Mandate | Engineering requirement |
|---|---|---|
| NM-1 | One-command execution, ≤ 3 min, end-to-end on sample data | `make run` (wraps `docker build` + `docker run`) completes build + run in < 180 s on a cold cache. **Rust compile time is the #1 risk** (see §6) |
| NM-2 | Strict dependency pinning | `uv.lock`, `Cargo.lock`, `rust-toolchain.toml`, base images pinned by digest |
| NM-3 | Invariant verification test suite | pytest + hypothesis + cargo test suites proving pricing invariants and Python↔Rust parity |
| NM-4 | No hardcoding / overfitting; out-of-sample + stress | Seeded random term-sheet generator; no lookup tables of answers; property-based tests; stress benchmark |
| NM-5 | Code freeze at Sunday 17:00 IST | Final push ≤ 16:00 IST Sun 2026-12-06; record SHA |

### 3.3 Repository schema (PDF p.2)
`README.md`, `SUBMISSION.md`, `Dockerfile` (or pinned lockfile), `src/`, `tests/` at the repo root. The Rust crate must therefore live **under `src/`** (proposed `src/bondpx_core/`).

### 3.4 SUBMISSION.md (PDF p.3)
≤ 800 words, fixed 8-section template incl. **mandatory AI Assistance Audit Log** with ≥1 documented AI-generated bug + diagnosis + fix. → We must keep a running AI log *during* development (task T-000-3).

### 3.5 Scoring (PDF p.4)
Correctness & invariants 35% · Engineering rigor 25% · Performance & quant depth 20% · Live defense 20%. → Prioritise correctness and tests over features; every module must be explainable line-by-line.

---

## 4. Intended users
1. **Automated evaluators** – run `make run`, run tests, feed out-of-sample term sheets / market data, stress workloads.
2. **Yubi platform engineers** – read SUBMISSION.md, interrogate design live, may change constraints live (e.g. "add a new day count", "price 10× more bonds").
3. (Implied product users) fixed-income desk / platform services pricing Indian corporate bonds & G-secs via API/batch.

---

## 5. Gaps / what must be built (all Proposed)
Everything: domain models, conventions library, schedule generator, pricer, yield solver, risk analytics, curve & spread module, elasticity module, Rust core + bindings, batch engine, CLI, REST API, sample-data generator, tests, benchmarks, Docker, docs, SUBMISSION.md.

Explicitly **not** needed (and not invented): user accounts, a relational database, a front-end SPA, external paid data feeds. See SYSTEM_ARCHITECTURE.md §9 for the rationale.

---

## 6. Risks
| # | Risk | Impact | Mitigation |
|---|---|---|---|
| R1 | Docker cold build of a PyO3 crate + Python deps exceeds 3 min | Instant fail on NM-1 | Day-1 spike (T-103) measuring cold build; minimal crate deps (pyo3, rayon only); `cargo-chef`-style dependency layer; release profile tuned for compile speed; Python fallback backend so the run still works if the extension is absent |
| R2 | Python↔Rust numeric drift | Parity tests fail / defence weakness | Same algorithm, same operation order, documented tolerance; schedules & dates compared exactly |
| R3 | Day-count / Indian convention misinterpretation | Wrong prices on evaluator data | Golden tests vs QuantLib (dev-only oracle) + hand-computed ISDA examples; conventions are data-driven and explicit in the term sheet |
| R4 | Scope creep (callables, amortisation, curves) eats the deadline | Missed freeze | MoSCoW labels on every task; cut line at Sat 21:00 IST (IMPLEMENTATION_PLAN §0) |
| R5 | "Price elasticity of demand" interpreted differently by graders | Lost marks on FR-7 | Deliver both interpretations, state the assumption in SUBMISSION.md, ask the coordinator (Q1) |
| R6 | Late push / wrong SHA | Disqualification | Freeze at 16:00 IST; tag `submission`; verify SHA on GitHub web |
| R7 | Windows dev machine vs Linux container differences (line endings, paths) | Build breaks only in CI/Docker | `.gitattributes` `* text=auto eol=lf`; build/test inside Docker from day 1 |
| R8 | Capacity: ~48 h of Must tasks vs ~50 usable hours (added in review) | Unfinished Must tasks | Walking skeleton (a Python-only product by Fri night); Rust is an accelerator behind capability routing; strict cut line at Sat 21:00 |
| R9 | Yield-convention mismatch vs graders' or QuantLib's definition (added in review) | "Wrong" prices on correct code | Both STREET and YF_COMPOUND are supported and selectable per bond; the default and the reasoning are stated in SUBMISSION.md |
| R10 | Toolchain missing on Windows (MSVC linker, make, WSL2) (added in review) | Day-1 blockage | T-000; WSL2/Codespace fallback |

---

## 7. Assumptions (to be stated in SUBMISSION.md)
- A1. Instruments in scope: fixed-rate bullet bonds, zero-coupon bonds, step-up coupon bonds, amortising/sinking bonds, callable bonds (yield-to-call/worst only — **no** option-adjusted/stochastic model). Floating-rate notes and inflation-linked bonds are out of scope.
- A2. Monetary amounts are computed in IEEE-754 `f64` with documented tolerance; reported cash amounts are rounded with an explicit rounding rule (half-even, configurable decimals). (Trade-off vs Decimal explained in SYSTEM_ARCHITECTURE §6.)
- A3. Holiday calendars are supplied as data (ISO date lists); we ship sample calendars (weekends + a sample Indian holiday list) and do not claim official completeness.
- A4. Sample/evaluation data is synthetic, produced by a seeded generator; no proprietary data is used.
- A5. Yield convention default: street-convention compounded yield at coupon frequency; alternative conventions selectable per term sheet.
- A6. The REST API has no multi-user auth; optional static API key for non-local deployments.
- A7. Settlement before the issue date (when-issued trading) is not supported and is rejected explicitly.
- A8. Holiday calendars have a validity horizon. Beyond it, only weekends are known, and affected rows carry a warning.
- A9. Prices are quoted per 100 of outstanding notional (the factor convention for amortising bonds).
- A10. Empirical demand elasticity is a correlational estimate from trade prints, not a causal demand curve.

## 8. Open questions (recorded resolutions, 2026-12-03)
| # | Question | Default / Resolution Applied (2026-12-03) |
|---|---|---|
| Q1 | "Price elasticity of demand": price–yield sensitivity, or quantity-demanded vs price from trade/RFQ data? | No answer, default applied (2026-12-03): implement both; headline = price–yield elasticity + duration/convexity; empirical demand elasticity as a separate module |
| Q2 | Should Indian corporate-bond conventions (SEBI uniform day-count / holiday rules for listed debt) be first-class? | No answer, default applied (2026-12-03): yes, as a named convention preset `IN_CORP`, with rules documented and flagged "verify against current SEBI circular" |
| Q3 | Do you know whether evaluators will supply data in a specific format? | No answer, default applied (2026-12-03): our own documented CSV/JSON schemas (DATABASE_DESIGN.md) + loader validation |
| Q4 | Candidate name, roll number, GitHub repo URL | Placeholders in SUBMISSION.md until provided; GitHub repo `https://github.com/Super-cod/yubi-challenge-bond-pricing` |
| Q5 | Is Docker Desktop installed and working on this Windows machine? | **Verified working (2026-12-03)** in T-000 (`docker run --rm hello-world` succeeded) |
| Q6 | Which yield convention do evaluators expect as the default (street periodic vs year-fraction/XIRR)? | No answer, default applied (2026-12-03): `STREET` by default; `IN_CORP` preset uses `YF_COMPOUND` annual |
