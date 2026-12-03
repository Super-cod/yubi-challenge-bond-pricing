# SYSTEM_ARCHITECTURE.md — `bondpx` Bond Pricing Engine (Proposed)

All content is **proposed design**. Nothing is implemented yet.

---

## 1. Overview

`bondpx` is a deterministic fixed-income pricing library with two interchangeable computational backends:

- **`python` backend**: a readable reference implementation. It is the source of truth for correctness.
- **`rust` backend** (`bondpx._core`, built with PyO3/maturin): the same algorithms, designed for throughput. Batches run in parallel with rayon.

Both sit behind one Python façade, which is exposed through three interfaces: a **library API**, a **CLI** (`bondpx run|price|yield|bench|serve|gen-data`), and a **REST API** (FastAPI).

```mermaid
flowchart LR
  subgraph Inputs
    TS[Term sheets CSV/JSON]
    MD[Market data JSON: curves, quotes]
    HC[Holiday calendars]
    TR[Trades/RFQs CSV - elasticity]
  end
  subgraph bondpx[Python package bondpx]
    IO[io: loaders + validators]
    M[models: pydantic domain objects]
    F[engine.facade]
    PY[python backend]
    RS[rust backend - bondpx._core]
    AN[analytics: risk, spreads, elasticity]
    CLI[cli]
    API[FastAPI app]
  end
  TS-->IO; MD-->IO; HC-->IO; TR-->IO
  IO-->M-->F
  F-->|backend=python|PY
  F-->|backend=rust|RS
  PY-->AN; RS-->AN
  CLI-->F; API-->F
  F-->OUT[results CSV/JSON + run report + benchmark report]
```

## 2. Module layout (proposed repo tree)

```
yubi-challenge-bond-pricing/
├── README.md  SUBMISSION.md  Dockerfile  Makefile  .dockerignore  .gitattributes  .gitignore
├── pyproject.toml  uv.lock  rust-toolchain.toml  Cargo.toml (workspace)  Cargo.lock
├── src/
│   ├── bondpx/                    # Python package
│   │   ├── __init__.py  __main__.py  version.py  errors.py  logging_config.py  config.py
│   │   ├── models/      termsheet.py  market.py  results.py  enums.py
│   │   ├── conventions/ dates.py  daycount.py  calendar.py  bdc.py  presets.py
│   │   ├── schedule/    generator.py
│   │   ├── pricing/     cashflows.py  accrued.py  pricer.py  solver.py  risk.py  callable.py
│   │   ├── curves/      curve.py  interpolation.py  bootstrap.py
│   │   ├── analytics/   spreads.py  elasticity.py
│   │   ├── engine/      backend.py  facade.py  batch.py  marshal.py
│   │   ├── io/          loaders.py  writers.py  datagen.py
│   │   ├── api/         app.py  routes.py  schemas.py  errors.py
│   │   ├── bench/       runner.py
│   │   └── cli.py
│   └── bondpx_core/               # Rust crate (cdylib) -> bondpx._core
│       ├── Cargo.toml
│       └── src/ lib.rs  types.rs  codes.rs(generated)  date.rs  daycount.rs  calendar.rs  bdc.rs
│                schedule.rs  cashflow.rs  pricer.rs  solver.rs  risk.rs  curve.rs  batch.rs  ffi.rs  error.rs
├── tests/  unit/ property/ golden/ parity/ invariants/ api/ e2e/ perf/ conftest.py  fixtures/
├── data/sample/  termsheets.csv  market.json  calendars.json  holidays_IN.csv  trades.csv
├── benchmarks/   (generated reports, git-ignored except README)
├── scripts/      gen_codes.py  check_submission_wordcount.py  time_cold_build.sh
├── .github/workflows/ci.yml   .pre-commit-config.yaml
└── docs/         (these planning documents)
```

## 3. Backend design (computation layers)

```mermaid
flowchart TB
  L1[Layer 1: Dates and calendars - serial day ints, holiday set, business-day adjust]
  L2[Layer 2: Day-count fractions - pure functions of dates plus convention]
  L3[Layer 3: Schedule - periods, stubs, EOM, adjustment]
  L4[Layer 4: Cash flows - coupon and principal amounts, step-ups, amortisation]
  L5[Layer 5: Pricing - discounting by yield or curve, accrued, clean/dirty]
  L6[Layer 6: Solvers - yield from price, Z-spread, YTW]
  L7[Layer 7: Analytics - duration, convexity, DV01, elasticity, spreads]
  L1-->L2-->L3-->L4-->L5-->L6-->L7
```

Each layer depends only on the layers below it. Layers 1–7 exist in both Python and Rust with **identical function signatures and operation order**, which is what makes the parity tests meaningful. **Exceptions (Python-only, off the hot path):** curve bootstrapping, G/I spreads and demand elasticity. Rust receives bootstrapped curves as pillar arrays. When the Rust backend lacks a capability (e.g. callables before T-410), the façade routes those rows to Python and merges results back in input order (§4).

### 3.1 Dates
- Internally a date is an `int32` serial: days since 1970-01-01, proleptic Gregorian. Python uses `datetime.date.toordinal() - 719163`. Rust uses its own civil-from-days algorithm (Howard Hinnant's), with no `chrono` dependency, to keep compile time down.
- A holiday calendar is a sorted `Vec<i32>` / `frozenset[int]` plus `valid_until`. Weekends are configurable (default Sat/Sun). **Weekday numbering: Mon = 0 … Sun = 6** everywhere (Python `weekday()`; Rust `(serial + 3).rem_euclid(7)`). Dates past `valid_until` are treated as weekends-only and flagged `W_CALENDAR_HORIZON`.

### 3.2 Business-day conventions (BDC)
`UNADJUSTED`, `FOLLOWING`, `MODIFIED_FOLLOWING`, `PRECEDING`, `MODIFIED_PRECEDING`.

### 3.3 Day-count conventions: exact definitions to implement
Notation: start date (Y1,M1,D1), end date (Y2,M2,D2). For 30/360-family conventions, `days = 360(Y2−Y1) + 30(M2−M1) + (D2−D1)` after the adjustments below, and `yf = days/360`.

| Code | Rule |
|---|---|
| `THIRTY_360_US` (Bond Basis, ISDA 2006 §4.16(f)) | If D1 = 31, set D1 = 30. If D2 = 31 and D1 ≥ 30, set D2 = 30. |
| `THIRTY_E_360` (Eurobond, §4.16(g)) | If D1 = 31, set D1 = 30. If D2 = 31, set D2 = 30. |
| `THIRTY_E_360_ISDA` (§4.16(h)) | If D1 is the last day of its month, set D1 = 30. If D2 is the last day of its month, set D2 = 30, **unless** D2 is the termination date and M2 = Feb. |
| `ACT_360` | yf = (d2 − d1) / 360 |
| `ACT_365F` | yf = (d2 − d1) / 365 |
| `ACT_ACT_ISDA` | Split the interval at Jan 1 boundaries. yf = Σ days in non-leap years / 365 + Σ days in leap years / 366. |
| `ACT_ACT_ICMA` | yf = (d2 − d1) / (f × (E − S)), where [S, E] is the regular reference coupon period that contains the interval. Stubs are split across notional reference periods. |
| `ACT_365_IN` (proposed preset for Indian corporates, **verify, see Q2**) | Interest for a period = notional × rate × days / D, where D = 366 if the period contains Feb 29 and 365 otherwise. |

### 3.4 Schedule generation
Inputs: `issue_date`, `first_coupon_date?`, `penultimate_coupon_date?`, `maturity_date`, `frequency ∈ {1, 2, 4, 12, 0 = zero-coupon}`, `stub ∈ {SHORT_FIRST, LONG_FIRST, SHORT_LAST, LONG_LAST}`, `eom: bool`, `bdc`, `payment_bdc`, `maturity_bdc`, `calendar`.

Algorithm (default backward generation from maturity):
1. Step back from maturity by `12/f` months to produce unadjusted dates. If `eom` is set and the anchor is a month-end, snap each date to month-end.
2. Stop at the first date ≤ issue date. Apply the stub rule: a short first stub keeps the residual period; a long first stub merges the residual into the first full period.
3. Explicit `first_coupon_date` / `penultimate_coupon_date` override the generated dates.
4. Accrual periods use the unadjusted dates. Payment dates are adjusted with `payment_bdc`. The maturity date is adjusted with `maturity_bdc`. Accrual-date adjustment is configurable (`adjust_accrual: bool`, default false). This matches common bond practice.
5. Output: a list of `Period{acc_start, acc_end, pay_date, ref_start, ref_end, is_stub}`.

### 3.5 Cash flows
- coupon_i = outstanding_notional_i × rate_i × yf(acc_start, acc_end). For `ACT_ACT_ICMA` on a regular period this reduces exactly to rate/f.
- `rate_i` comes from the step schedule (the last step date ≤ acc_start).
- Principal: a bullet bond repays at maturity. An amortising bond takes an explicit `[(date, amount)]` list. Invariant: the principal amounts sum to the face value.
- Ex-coupon / record date: if settlement > `pay_date − record_days` (business days), the buyer does not receive that coupon and the accrued interest becomes negative.

### 3.6 Pricing by yield (revised in review F-09/F-10)
Settlement rules (exact): settle < issue → `E_VALIDATION`; settle ≥ maturity → `E_SETTLED_AFTER_MATURITY`. `prev` = the last accrual date ≤ settle, `next` = the first accrual date > settle. A coupon falling **on** the settlement date belongs to the seller. Ex-coupon applies iff `record_days > 0` and `settle ≥ add_business_days(pay_date(next), −record_days)`.

Let `k = yield_frequency` (default: the coupon frequency, or 1 for zeros). Let `w = yf(settle, next) / yf(prev, next)` (bond day count; ICMA uses the reference period). Two discounting conventions are selectable per bond:

| `yield_convention` | Exponent `e_i` of the i-th remaining flow | Where it's used |
|---|---|---|
| `STREET` (default) | `e_1 = w`; `e_i = e_{i−1} + L_{i−1→i}`, where `L` = 1 for a regular period and `f · yf_ICMA` for a stub (so stubs are counted in reference-period units) | ICMA / 30/360 market quoting |
| `YF_COMPOUND` | `e_i = k · yf(settle, pay_i)` with the bond's day count | QuantLib `Compounded` default; Indian corporate XIRR-style (`k = 1`, ACT/365) |

```
P_dirty(y) = Σ_i CF_i / (1 + y/k)^(e_i)
AI         = coupon_current × yf(prev, settle) / yf(prev, next)   (ICMA form)
           = outstanding × rate × yf(prev, settle)                 (other day counts)
P_clean    = P_dirty − AI
```

- **Quoting basis:** all prices are **per 100 of outstanding notional at settlement**. For a bullet bond this is the same as per 100 face. For amortising bonds it's the market factor convention.
- `last_period_simple = true` with exactly one flow remaining: `P_dirty = CF_N / (1 + y × yf(settle, maturity))`.
- Zero-coupon bonds use `YF_COMPOUND` with `k = yield_frequency` (default 1).
- Valid yield domain: `1 + y/k > 0` (and `1 + y·yf > 0` for simple). Outside it, `E_VALIDATION`.
- **Why both conventions:** STREET and QuantLib's year-fraction exponent agree only when `k·yf` of each period equals 1 exactly (ICMA, 30/360 regular). For ACT/365F semi-annual bonds they differ by around 1e-4 in price, so golden tests must compare like with like.

### 3.7 Pricing on a curve
- `ZeroCurve{pillars t_k (year fractions, ACT/365F), zero rates z_k (continuous)}`.
- Interpolation: `LINEAR_ZERO` (default) or `LOG_LINEAR_DF`. Extrapolation is flat in zero rate.
- `DF(t) = exp(−z(t)·t)`, with t = ACT/365F from the curve's `as_of`. The value is taken **at settlement**: `P_dirty = Σ CF_i · DF(t_i) · exp(−s·(t_i − t_s)) / DF(t_s)`, where `t_s` is the settlement time and `s` is the Z-spread. Flows paid on or before settle are excluded.
- G-spread is defined only for curves supplied as `PAR_YIELDS`; otherwise it is null with `W_NO_PAR_CURVE`.
- Bootstrapping from par yields (benchmark bonds) solves pillar by pillar. Each pillar uses a 1-D Brent solve so that the benchmark reprices to par within 1e-10.

### 3.8 Solvers (deterministic)
- **Yield from price:** Newton–Raphson with the analytic derivative `dP/dy`. Start at `y0 = coupon rate` (or 5% for zeros). Stop when |ΔP| < 1e-12 × 100 or after 50 iterations. If Newton leaves the bracket or stalls, fall back to **Brent** on [−0.5, 5.0] (−50% to 500%) with tolerance 1e-14 and at most 200 iterations. Non-convergence raises `SolverError` with diagnostics. The iteration order is fixed and there is no randomness.
- **Z-spread from price:** Brent on [−0.2, 2.0].
- **YTW:** compute the yield to each call date (call price as the redemption) and to maturity, then take the minimum.

### 3.9 Analytics
- Macaulay duration `D_mac = (1/P) Σ t_i · PV_i`, with t_i in years, i.e. (i − 1 + w)/f.
- Modified duration `D_mod = D_mac / (1 + y/f)`.
- Convexity `C = (1/P) · ∂²P/∂y²`, analytic.
- DV01 = −∂P/∂y × 0.0001 × (notional/100).
- Effective duration/convexity by bump-and-reprice (±1 bp on yield or curve), for curve and callable pricing.
- **Price–yield elasticity** `E = (∂P/P)/(∂y/y) = −D_mod · y`.
- **Empirical demand elasticity (FR-7b):** from trades or RFQs `(bond_id, date, price, quantity, side)`, fit `ln Q = α + ε·ln P + controls(rating bucket, tenor bucket)` by OLS. Report ε with HC1 robust standard errors, a 95% CI, R², and n. Buckets with n < 30 are flagged as insufficient. Implemented with numpy linear algebra only (no statsmodels), so the math stays explainable.

## 4. Engine façade and batch path

```mermaid
sequenceDiagram
  participant U as CLI/API caller
  participant F as engine.facade
  participant V as io.validators
  participant B as backend (py|rust)
  participant W as io.writers
  U->>F: price_batch(termsheets, market, settle, backend)
  F->>V: validate + normalise (pydantic)
  V-->>F: List[TermSheet] or ValidationError(row, field)
  F->>F: marshal to columnar arrays (engine.marshal)
  F->>B: price_batch(arrays)
  B-->>F: results arrays + per-row status codes
  F->>W: write results (stable column order, fixed float format)
  W-->>U: path + summary (counts, errors, timings)
```

- **Marshalling:** term sheets are flattened into a struct-of-arrays representation (numpy arrays plus offset arrays for variable-length step and call schedules). This crosses the FFI boundary **once per batch**, not once per bond.
- **Parallelism:** the Rust backend uses `rayon` `par_iter` over independent bonds and collects into a pre-sized output vector **by index**. The output order is therefore deterministic, and there are no cross-bond floating-point reductions. The Python backend runs serially.
- **Per-row errors:** a bad bond yields a status code plus a message in its row and never aborts the batch.
- The GIL is released during the Rust batch (`py.allow_threads`).
- **FFI input validation:** before any parallel work, Rust checks array lengths, contiguity, CSR offset monotonicity/bounds, enum ranges and index bounds, and raises `ValueError` naming the array. Per-item `catch_unwind` maps panics to `E_INTERNAL`. The rayon pool is built once per thread count and cached.
- **Capability routing:** `Backend.capabilities` (e.g. `{"callable", "curve"}`). The façade partitions rows, runs each partition on a capable backend, and merges by original index. The `backend` column records which backend priced each row.

## 5. Interfaces

### 5.1 CLI (Typer)
`bondpx run` (the end-to-end sample run used by `make run`), `bondpx price`, `bondpx yield`, `bondpx schedule`, `bondpx bench`, `bondpx serve`, `bondpx gen-data --seed N --count M`.

### 5.2 REST API
See API_SPECIFICATION.md. FastAPI with pydantic v2 schemas. CPU-bound routes are sync `def`, so they run in the threadpool and never block the event loop. The engine is stateless and therefore thread-safe; the only shared state is the cached rayon pool, which is thread-safe by construction. A per-request compute timeout applies. Errors use RFC 7807 `application/problem+json`. OpenAPI/Swagger is served at `/docs`, which is the UI for SUBMISSION §3. No custom front end is planned. A small static demo page is an optional *Could* item.

## 6. Numerical policy (determinism and precision)
- Analytics are computed in `f64`. Decimal is not used because `Decimal` is 50–100× slower and Rust has no zero-cost equivalent. Price accuracy is bounded by the solver tolerance (1e-12), well below market tick size (1e-4 per 100).
- Reported cash amounts are rounded at output only, with **round-half-even** to `amount_decimals` (default 6 for analytics and 2 for cash flows). No rounding happens inside computations.
- Bit-for-bit determinism within a backend: there is no fast-math, `-C target-cpu=native` is not used, and no `mul_add` (rustc never contracts to FMA on its own, so explicit `*` then `+` matches Python). Sums use a fixed order.
- Output formatting normalises `-0.0` to `0.0`. Python `math.pow`/`**` and Rust `f64::powf` both call the platform libm inside the same container, but that is not guaranteed bit-identical across platforms. That is why the parity contract is tolerance-based for floats.
- Cross-backend parity tolerance: dates and integer outputs must match **exactly**. Prices and yields must satisfy |Δ| ≤ 1e-9 (absolute, per 100 face). Durations must satisfy |Δ| ≤ 1e-9. This is documented and tested.
- A determinism test runs the same batch twice in each backend and compares SHA-256 hashes of the output file.

## 7. Error handling and logging
- Exception hierarchy (`errors.py`): `BondPxError` → `ValidationError`, `ConventionError`, `ScheduleError`, `SolverError`, `MarketDataError`, `BackendError`. Rust has a matching `enum CoreError`, which the FFI layer maps to the Python classes.
- Logging uses the stdlib `logging` module with a JSON formatter (one log line per event) on stderr. Levels come from `BONDPX_LOG_LEVEL`. Each batch has a `run_id` that is passed in as input or derived as a hash of the inputs; it is never random, to preserve determinism. Results never contain timestamps, while the separate run report does.
- The API logs request id, route, status and latency, and never logs full payloads at INFO.

## 8. Security considerations (proportionate to scope)
- All inputs are validated by pydantic with strict types. Request size is limited (max batch size `BONDPX_MAX_BATCH`, default 100,000) and so is body size.
- No eval, no pickle, and no shell-outs on user input. The CSV loader rejects formula-like cells (`=`, `+`, `-`, `@` prefixes in string fields) only when writing CSVs, to prevent CSV injection in outputs.
- An optional `X-API-Key` header is enforced when `BONDPX_API_KEY` is set. It is compared in constant time.
- The container runs as a non-root user from a slim base image pinned by digest, with no secrets baked in.
- Dependency audit: `pip-audit` and `cargo audit` run in CI.
- **Added in review (F-22…F-24):** the body limit is enforced on the streamed body (chunked requests too); list-length and string-length caps stop a single hostile term sheet from exhausting CPU or memory; the schedule is capped at 1,200 periods; the per-request timeout returns 503 `E_TIMEOUT`; `X-Request-ID` is sanitised (log-injection guard); there is no CORS (same-origin only); `/docs` and `/openapi.json` are public by design. The FFI layer validates all arrays (see §4). Supply chain: lockfiles enforced (`--frozen`/`--locked`), Python hashes required in Docker, base images and GitHub Actions pinned by digest/SHA, and gitleaks runs in a pre-commit hook and CI because the repo is public.
- **Not mitigated (documented limitation):** there is no rate limiting. That belongs to an ingress/API gateway in production.

## 9. Not included (and why)
| Not built | Reason |
|---|---|
| Relational database | The PDF requires pricing, not persistence. Inputs and outputs are files or requests. A DB would add container start-up time against the 3-minute limit and give graders nothing to assess. DATABASE_DESIGN.md defines the data contracts and the 10× scale storage plan. |
| User auth / RBAC | There are no users in scope. An optional API key covers non-local deployment. |
| SPA front end | "UI wherever applicable": Swagger plus CLI is enough. Effort goes to correctness, which carries 35% of the score. |
| OAS / stochastic callable models, FRNs, ILBs | Out of scope for 3 days. Listed in SUBMISSION §7 as the extension path. |

## 10. Deployment
A multi-stage Docker build: (1) a Rust builder compiles the wheel via maturin, (2) a Python runtime installs the wheel plus locked dependencies, (3) an optional `test` target adds dev dependencies. Details are in DEPLOYMENT_PLAN.md.

## 11. Scalability at 10× (for SUBMISSION §7)
- **Bottleneck 1:** Python-side marshalling and pydantic validation dominate once the Rust core is fast. Remedy: validate with a columnar fast path (vectorised numpy checks) and keep pydantic only for the API single-bond path.
- **Bottleneck 2:** schedule generation repeated for bonds sharing the same structure. Remedy: cache schedules keyed by a hash of the convention tuple and dates.
- **Bottleneck 3:** one process. Remedy: shard batches across workers by `bond_id` hash, with a stateless API behind a load balancer. Curve snapshots go to object storage or Parquet, plus a Postgres metadata store (DATABASE_DESIGN §5).
