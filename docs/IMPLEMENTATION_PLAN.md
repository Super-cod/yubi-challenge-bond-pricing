# IMPLEMENTATION_PLAN.md: Task-by-Task Roadmap (Problem 1, Python + Rust)

**How to use this document:** give Claude Code **one task ID at a time**, e.g. "Implement T-304 from docs/IMPLEMENTATION_PLAN.md". Each task names its files, dependencies, steps and acceptance criteria. The design it implements lives in SYSTEM_ARCHITECTURE.md (algorithms and math), DATABASE_DESIGN.md (schemas) and API_SPECIFICATION.md (endpoints). **Do not redesign during a task.** If a task can't be done as written, stop and update the design doc first.

Priority: **M** = Must (required for the submission), **S** = Should, **C** = Could (only if ahead of schedule). Est = focused hours.

---

## 0. Schedule and cut lines (IST)

**Execution principle (revised in review, see PLAN_REVIEW.md F-01):** build a **walking skeleton** first. By Friday night, a complete *Python-only* product runs end to end through `make run`: load → price → write → Docker. Rust is then added as an accelerator behind an interface that already works. A slipping Rust port can therefore never leave the submission without a working product.

| Window | Goal | Tasks |
|---|---|---|
| Thu 03 Dec, 15:00–23:30 | Environment, admin, skeleton, **Docker/maturin cold-build spike**, enums/models | T-000, P0, P1, T-201…T-204 |
| Fri 04 Dec, 09:00–23:30 | Python core (M only) + loaders/writers/datagen + engine (python backend) + CLI `run` + golden tests. **Exit criterion: `make run` works with the Python backend** | T-205…T-207, T-301…T-310, T-317, T-501…T-505, T-701 |
| Sat 05 Dec, 09:00–14:00 | API + security + property/invariant/adversarial/API tests | T-506, T-507, T-509, T-601, T-602, T-604, T-702, T-703, T-706, T-708, T-711 |
| Sat 05 Dec, 14:00–23:30 | Rust M tasks + parity + determinism + FFI robustness | T-401…T-409, T-411…T-413, T-704, T-705, T-709, T-710 |
| **Sat 21:00 cut line** | If Rust price/yield parity isn't green, ship `BONDPX_BACKEND=auto` with only the green Rust kernels. Capability routing (T-503) sends everything else to Python. The **S** tasks still open move to "Future work" in SUBMISSION §7 | — |
| Sun 06 Dec, 08:00–13:00 | S tasks if time allows (T-311…T-316, T-410, T-508), perf, Docker final, CI, security | P6, P8, P9 |
| Sun 06 Dec, 13:00–15:30 | README, SUBMISSION.md, defence notes | P10 |
| **Sun 16:00** | **Final push + tag + SHA recorded** (1 h buffer before the 17:00 hard cutoff) | T-1006 |

**Capacity check (added in review):** the M tasks add up to about 48 focused hours. There are about 50 usable hours, assuming 7 h sleep per night. With Claude Code implementing and you reviewing, that is feasible but leaves little slack. **S tasks are only started once every M task in their phase is green.** C tasks are expected to be skipped.

Dependency overview (revised):
```mermaid
flowchart LR
  T000[T-000 env] --> P0 --> P1 --> P2 --> P3M[P3 Must tasks]
  P3M --> SK[T-501..T-505 Python-only engine + CLI run]
  SK --> API[P5 API] --> P6
  SK --> T701[P7 golden / property / invariants]
  SK --> P4[P4 Rust kernels] --> T704[T-704 parity / T-705 determinism]
  P3M --> P3S[P3 Should tasks] --> T410[T-410 Rust curves]
  T704 --> P8 --> P9 --> P10
  P6 --> P9
```

---

## Phase 0: Admin and process

### T-000 · Developer environment setup on Windows (M, 0.75h). *Added in review (F-02)*
- **Objective:** Install and verify every tool the later tasks assume, on this Windows 11 machine.
- **Why:** These were hidden dependencies. Rust on Windows needs the MSVC Build Tools (the linker). Git Bash has no `make`. Docker needs WSL2. Without these, T-101…T-104 fail.
- **Files:** none in the repo. Record the tool versions in `docs/DEPLOYMENT_PLAN.md` §6.
- **Depends:** none. **Tech:** rustup + MSVC Build Tools ("Desktop development with C++"), uv, Python 3.12 (via `uv python install 3.12`), Docker Desktop (WSL2 backend), git, gh, GNU make (`winget install ezwinports.make` or run inside WSL).
- **Steps:** install each tool, then run `rustc -V`, `cargo -V`, `uv --version`, `docker run --rm hello-world`, `gh auth status` and `make -v`.
- **Acceptance:** all commands succeed; a hello-world PyO3 build is not required yet (that's T-102).
- **Pitfalls:** corporate or antivirus software blocking the Docker WSL2 VM; insufficient disk (Rust and Docker together need about 10 GB). **Fallback:** do all development inside WSL2 Ubuntu or a GitHub Codespace, which also matches the Linux grader more closely.
- **Tests:** n/a.

### T-001 · Confirm open questions with coordinator (M, 0.25h)
- **Objective:** Resolve PROJECT_ANALYSIS Q1 (meaning of "price elasticity of demand") and Q2 (Indian conventions). Collect Q4 (name, roll no, repo URL).
- **Why:** Q1 decides FR-7's headline; mis-scoping it costs marks.
- **Files:** `docs/PROJECT_ANALYSIS.md` §8 (record the answers).
- **Depends:** none. **Tech:** none.
- **Steps:** 1) Message the campus coordinator with Q1/Q2. 2) Record the answer or "no answer, default applied" with the date.
- **Output:** an updated §8. **Acceptance:** every question has a recorded resolution.
- **Pitfalls:** don't block on a reply; proceed with the defaults.
- **Tests:** n/a.

### T-002 · Create GitHub repo and local git (M, 0.25h)
- **Objective:** A public repo `yubi-challenge-bond-pricing` with `main` branch, cloned into the project folder.
- **Why:** Submission requires a public repo plus a frozen SHA. Commit history also shows engineering process.
- **Files:** `.gitignore` (Python, Rust `target/`, `.venv/`, `out/`, `benchmarks/*.json`), `.gitattributes` (`* text=auto eol=lf`, `*.sh eol=lf`).
- **Depends:** none. **Tech:** git, gh CLI.
- **Steps:** `git init`; add the two files; commit "chore: init"; `gh repo create --public --source . --push`. Add `.env*` to `.gitignore`. Add a `pre-commit` config running `gitleaks` (pinned) so no secret is ever committed to a public repo.
- **Output:** remote repo. **Acceptance:** `git ls-remote` shows `main`, and the `docs/` planning files are committed.
- **Pitfalls:** CRLF on Windows breaks shell scripts and Docker; `.gitattributes` must come first. The repo is public from minute one, so never commit personal data other than what SUBMISSION.md requires.
- **Tests:** n/a.

### T-003 · Start AI Assistance Audit Log (M, 0.1h, then ongoing)
- **Objective:** Keep a running log of AI-generated mistakes. It feeds SUBMISSION §8, which is mandatory.
- **Files:** `docs/AI_AUDIT_LOG.md` with the table `date | tool | task | what AI produced | how detected (test/name) | root cause | fix commit`.
- **Depends:** T-002. **Acceptance:** ≥ 3 genuine entries by T-1004, each tied to a failing test or review finding.
- **Pitfalls:** don't fabricate entries. Golden tests (T-701) are the natural detector, e.g. an ACT/ACT ICMA stub mistake or a 30/360 D2 rule mistake.

---

## Phase 1: Foundation

### T-101 · Python project scaffold with uv (M, 0.5h)
- **Objective:** `pyproject.toml` with maturin as build backend, a `src/bondpx` package, and locked deps.
- **Why:** Mandate NM-2 (pinning). A single build tool keeps Python + Rust packaging coherent.
- **Files:** `pyproject.toml`, `uv.lock`, `src/bondpx/__init__.py`, `src/bondpx/version.py` (`__version__ = "0.1.0"`), `src/bondpx/__main__.py` (calls `cli.app()`), `.python-version` (`3.12`).
- **Depends:** T-002. **Tech:** Python 3.12, uv, maturin.
- **Steps:**
  1. `[build-system] requires = ["maturin==<pinned>"]`, `build-backend = "maturin"`.
  2. `[tool.maturin] manifest-path = "src/bondpx_core/Cargo.toml"`, `python-source = "src"`, `module-name = "bondpx._core"`, `features = ["pyo3/extension-module"]`. The `extension-module` feature is enabled **only here**, never as a default in `Cargo.toml`. If it were on by default, `cargo test` would fail to link against libpython on Linux (review F-05).
  3. Runtime deps (exact `==` pins resolved at setup time): `numpy`, `pydantic`, `fastapi`, `uvicorn`, `typer`, `orjson`.
  4. Dev group: `pytest`, `pytest-cov`, `hypothesis`, `httpx`, `QuantLib` (test-only oracle), `ruff`, `mypy`, `pip-audit`.
  5. `uv lock`; commit `uv.lock`.
- **Output:** an importable `bondpx` (without `_core` until T-103). **Acceptance:** `uv run python -c "import bondpx; print(bondpx.__version__)"` prints `0.1.0`; `uv lock --check` passes.
- **Pitfalls:** QuantLib wheels must exist for py3.12 on linux/amd64 and win_amd64 (verify). If not, golden values get computed offline and stored as fixtures with provenance.
- **Tests:** smoke import test in T-108.

### T-102 · Rust toolchain and crate skeleton (M, 0.5h)
- **Objective:** A compilable PyO3 crate exposing `version()`.
- **Files:** `rust-toolchain.toml` (pinned `channel = "<exact stable version>"`, `profile = "minimal"`), root `Cargo.toml` (`[workspace] members = ["src/bondpx_core"]`, `resolver = "2"`), `src/bondpx_core/Cargo.toml`, `src/bondpx_core/src/lib.rs`, `Cargo.lock`.
- **Depends:** T-101. **Tech:** Rust stable, pyo3, numpy (rust-numpy), rayon.
- **Steps:**
  1. Crate `bondpx_core`, `crate-type = ["cdylib", "rlib"]` (rlib enables `cargo test`).
  2. Deps with `=` exact pins: `pyo3` (**no abi3**: we target only CPython 3.12, and rust-numpy's abi3 support is limited; review F-05), `numpy`, `rayon`. **No other runtime deps** (compile time, R1). Dev-dependencies are allowed (they don't affect the runtime image): `proptest` (pinned) for T-709.
  3. `[profile.release] opt-level = 3, lto = "thin", codegen-units = 16, debug = false, panic = "unwind"`.
  4. `#[pymodule] fn _core(m)` registers `version()`.
- **Output:** `cargo build --release` succeeds; `maturin develop` makes `bondpx._core.version()` work.
- **Acceptance:** `uv run python -c "import bondpx._core as c; print(c.version())"`.
- **Pitfalls:** pyo3 and rust-numpy versions must be mutually compatible (check the rust-numpy README matrix). `cargo test` needs `PYO3_PYTHON` pointing at the same Python 3.12 interpreter.
- **Tests:** `tests/unit/test_smoke.py::test_core_version`.

### T-103 · Docker cold-build spike (M, 1h). **Critical risk R1**
- **Objective:** Prove `docker build` (cold, no cache) plus a trivial `docker run` finishes in **< 150 s**, leaving headroom under the 180 s budget.
- **Files:** `Dockerfile` (draft multi-stage, see DEPLOYMENT_PLAN §2), `.dockerignore`, `scripts/time_cold_build.sh`.
- **Depends:** T-102. **Tech:** Docker, maturin, uv.
- **Steps:**
  1. Write the multi-stage Dockerfile per DEPLOYMENT_PLAN §2. The builder is **`python:3.12-slim-bookworm` + rustup (minimal profile, toolchain from `rust-toolchain.toml`)**, not the `rust` image: Debian bookworm's apt has only Python 3.11, so a `rust` base image can't provide python3.12 (review F-04). Base images are pinned by `@sha256:` digest. Build the wheel with `maturin build --release --locked --compatibility off` (or `--auditwheel skip`), because the wheel is only consumed inside the same container.
  2. Order layers: copy `Cargo.toml` and `Cargo.lock` first, then `cargo fetch`; copy `pyproject.toml` and `uv.lock`, then `uv sync --frozen --no-dev`; copy sources last.
  3. `scripts/time_cold_build.sh`: `docker builder prune -af && time docker build -t bondpx . && time docker run --rm bondpx python -c "import bondpx._core"`.
  4. Record the timings in `docs/DEPLOYMENT_PLAN.md` §6.
- **Output:** measured cold-build time. **Acceptance:** < 150 s. Otherwise apply the remediations in DEPLOYMENT_PLAN §3 in order and re-measure.
- **Pitfalls:** the grader's machine may be slower, so keep ≥ 30 s headroom. Docker Desktop on Windows must use the WSL2 backend (Q5).
- **Tests:** manual timing, repeated in T-903.

### T-104 · Makefile with one-command targets (M, 0.3h)
- **Objective:** Targets `run`, `test`, `bench`, `serve`, `lint`, `build`, `dev`, `clean`.
- **Files:** `Makefile`.
- **Depends:** T-103.
- **Steps:** `run: docker build -t bondpx . && mkdir -p out && docker run --rm --user "$$(id -u):$$(id -g)" -v "$(CURDIR)/out:/app/out" bondpx bondpx run --data data/sample --out out`. `test: docker build --target test -t bondpx-test . && docker run --rm bondpx-test`. `dev: uv sync && uv run maturin develop --release`. Also add a `run-nomount` target that runs without a volume and prints the summary only, as the fallback when host mounts fail.
- **Acceptance:** `make run` works on Linux/macOS and in Git Bash on Windows, and the output files on the host are owned by the invoking user.
- **Pitfalls:** if the container's non-root `app` user writes to a host-mounted directory, the files end up owned by a foreign UID, or the write fails with "permission denied" (review F-06); `--user` fixes this. `$(PWD)` volume paths on Windows Git Bash need `MSYS_NO_PATHCONV=1`; document it in the README. The README must also show the raw `docker build`/`docker run` commands for graders without make.
- **Tests:** e2e in T-708.

### T-105 · Error hierarchy (M, 0.3h)
- **Objective:** Implement `errors.py` per SYSTEM_ARCHITECTURE §7, with an error-code attribute per class.
- **Files:** `src/bondpx/errors.py`.
- **Depends:** T-101.
- **Steps:** `class BondPxError(Exception): code = "E_INTERNAL"`, plus subclasses with codes from DATABASE_DESIGN §3.5. Each carries `context: dict`.
- **Acceptance:** every code in §3.5 maps to exactly one class. **Tests:** `tests/unit/test_errors.py`.

### T-106 · Logging and config (M, 0.4h)
- **Objective:** JSON logging to stderr, plus env-driven config.
- **Files:** `src/bondpx/logging_config.py`, `src/bondpx/config.py` (pydantic-settings-free: plain `os.environ` reads with defaults: `BONDPX_LOG_LEVEL=INFO`, `BONDPX_BACKEND=auto`, `BONDPX_MAX_BATCH=100000`, `BONDPX_MAX_BODY_MB=50`, `BONDPX_API_KEY` unset, `BONDPX_THREADS` = CPU count).
- **Depends:** T-101.
- **Acceptance:** `configure_logging()` is idempotent and emits valid JSON lines. Invalid env values raise a clear `ValueError` at startup.
- **Tests:** `tests/unit/test_config.py` (monkeypatched env).

### T-107 · Lint/type config (S, 0.2h)
- **Files:** `pyproject.toml` `[tool.ruff]`, `[tool.mypy] strict = true` for `src/bondpx`.
- **Acceptance:** `uv run ruff check . && uv run mypy src/bondpx` pass on the skeleton. `cargo clippy -- -D warnings` passes.

### T-108 · Test harness skeleton (M, 0.3h)
- **Files:** `tests/conftest.py` (fixtures: `sample_dir`, `engine_py`, `engine_rs` with skip if `_core` is missing, **except** when `BONDPX_REQUIRE_RUST=1`, which turns the skip into a failure so CI and the Docker test stage can't silently skip parity; review F-17), `tests/unit/test_smoke.py`, `pytest` config in `pyproject.toml` (`markers = golden, property, parity, invariant, api, e2e, perf, slow`; `perf` and `slow` deselected by default; `timeout = 60` per test via `pytest-timeout`).
- **Hypothesis profiles:** `dev` (max_examples 500) and `ci` (max_examples 200, `derandomize=True`, `deadline=None`), selected by `HYPOTHESIS_PROFILE`. CI runs must be reproducible, never flaky.
- **Coverage:** `[tool.coverage.paths]` maps `src/bondpx` and `*/site-packages/bondpx` to the same source, so coverage is correct when tests run against the installed wheel in Docker.
- **Depends:** T-101, T-102.
- **Acceptance:** `uv run pytest` passes with ≥ 1 test.

---

## Phase 2: Data models and contracts

### T-201 · Enums and code tables (M, 0.4h)
- **Objective:** Define every enum from DATABASE_DESIGN §2.1 / §3.5 with stable integer codes.
- **Files:** `src/bondpx/models/enums.py`.
- **Steps:** `class DayCount(IntEnum)` etc., with codes starting at 0 in the order listed in DATABASE_DESIGN. `Frequency` is validated against the allowed set.
- **Acceptance:** every enum value has a unique code. **Tests:** `tests/unit/test_enums.py`.

### T-202 · Rust code-table generator (M, 0.3h)
- **Objective:** Generate `src/bondpx_core/src/codes.rs` from `enums.py` so codes can't drift.
- **Files:** `scripts/gen_codes.py`, `src/bondpx_core/src/codes.rs` (generated and committed, with a header comment "GENERATED – do not edit").
- **Depends:** T-201, T-102.
- **Acceptance:** `tests/parity/test_codes_in_sync.py` regenerates into a temp file and compares it byte-for-byte with the committed file.

### T-203 · Pydantic domain models (M, 1.5h)
- **Objective:** Implement `TermSheet`, `CouponStep`, `AmortizationEntry`, `CallEvent`, `CalendarSpec`, `Quote`, `CurveSpec`, `MarketSnapshot`, `Period`, `Cashflow`, `PricingResult`, `RunReport`.
- **Files:** `src/bondpx/models/termsheet.py`, `market.py`, `results.py`.
- **Depends:** T-201, T-105.
- **Steps:**
  1. `model_config = ConfigDict(frozen=True, strict=True, extra="forbid")`.
  2. Field constraints exactly per DATABASE_DESIGN §2.1.
  3. Cross-field validators: issue < maturity; **freq 0 ⇔ zero-coupon, and freq 0 requires coupon_rate == 0** (anything else is `E_VALIDATION`, with no silent reinterpretation; review F-12); coupon_rate > 0 requires freq > 0; first/penultimate dates within range and ordered; step dates strictly increasing and within (issue, maturity); amortisation sums to face (abs tol 1e-9) and each amount > 0; call dates in (issue, maturity), strictly increasing, call price > 0; all dates within 1900-01-01…2200-12-31; all floats finite (reject NaN/±inf explicitly, because pydantic accepts `nan` by default; set `allow_inf_nan=False`); `face_value` ≤ 1e12; ISIN checksum (Luhn on expanded letters) when present; `bond_id` regex.
  4. `preset` expansion in a `model_validator(mode="before")`, with the preset tables living in `src/bondpx/conventions/presets.py`: fill only the fields that are absent (`IN_GSEC` = THIRTY_360_US, freq 2, FOLLOWING, STREET yield; `IN_CORP` = ACT_365_IN, FOLLOWING coupon, PRECEDING maturity, `YF_COMPOUND` yield with `yield_frequency = 1`). **Mark the preset rules as "verify against current regulations" in a docstring.**
  5. New fields from review F-09: `yield_convention ∈ {STREET, YF_COMPOUND}` (default STREET), `yield_frequency` (default = coupon frequency, or 1 for zeros), `last_period_simple: bool` (default false).
- **Output:** validated immutable models. **Acceptance:** every constraint has a failing-input unit test, and error messages name the field.
- **Pitfalls:** with `strict=True`, CSV strings won't coerce to dates, so the loaders (T-205) must convert before constructing models. JSON input for the API uses `model_validate_json`, which handles ISO dates in strict mode.
- **Tests:** `tests/unit/test_models.py`: ≥ 1 valid and ≥ 1 invalid case per constraint.

### T-204 · Date serial utilities (M, 0.3h)
- **Objective:** `to_serial(date) -> int` and `from_serial(int) -> date` (epoch 1970-01-01), plus `is_leap`, `days_in_month`, `is_month_end`, `add_months(date, n, eom: bool)`.
- **Files:** `src/bondpx/conventions/dates.py`.
- **Steps:** `add_months` clamps the day to month length; with `eom=True` and an input at month-end, it returns the month-end.
- **Acceptance:** round-trip over 1900–2200 succeeds; `add_months(2024-01-31, 1) = 2024-02-29`; `add_months(2023-02-28, 1, eom=True) = 2023-03-31`.
- **Tests:** `tests/unit/test_dates.py` plus a hypothesis round-trip.

### T-205 · Loaders and validators (M, 1h)
- **Objective:** Load `termsheets.csv` **or `termsheets.json`** (array of term-sheet objects, same fields as the API; chosen by file extension; review F-15, since evaluators may bring JSON), `market.json`, `holidays_*.csv`, `calendars.json` and `trades.csv` into models. Collect per-row errors instead of failing fast.
- **Files:** `src/bondpx/io/loaders.py`.
- **Depends:** T-203, T-204.
- **Steps:** use the `csv` stdlib (no pandas, to keep the image small and deterministic). Parse JSON-in-CSV columns with `json.loads`. Return `LoadResult(valid: list[TermSheet], errors: list[RowError(row_no, bond_id, field, msg)])`. Reject duplicate `bond_id`s (all occurrences become errors; never "first wins"). Validate referential integrity: every term sheet's `calendar` exists (`E_VALIDATION`); every quote's `bond_id` exists (unknown quote → warning, ignored); every `Z_SPREAD` quote's `curve_id` exists (`E_MARKET_CURVE`). Limit file size (`BONDPX_MAX_INPUT_MB`, default 2048) and field size (`csv.field_size_limit`) so pathological inputs fail cleanly.
- **Acceptance:** a malformed row produces a `RowError` and the remaining rows still load. A UTF-8 BOM is tolerated. Unknown columns are a hard error (prevents silent typos such as `day_cout`).
- **Pitfalls:** Windows-written CSVs (BOM, CRLF), empty strings vs missing values, scientific-notation floats, and a header-only file (0 bonds is valid and produces empty outputs, not a crash).
- **Tests:** `tests/unit/test_loaders.py` with fixture files in `tests/fixtures/` (good, BOM, bad dates, duplicate id, bad JSON column).

### T-206 · Writers (M, 0.5h)
- **Objective:** Write `results.csv`, `cashflows.csv`, `run_report.json` and `elasticity.json` in the exact column order of DATABASE_DESIGN §3.
- **Files:** `src/bondpx/io/writers.py`.
- **Steps:** format floats with `format(x, ".10f")` (NaN → empty string; **normalise `-0.0` and anything that formats as `-0.0000000000` to `0.0000000000`**, because a sign-of-zero difference between backends would break byte-level determinism; review F-20). Add a `warnings` column (semicolon-joined codes, sorted). Use LF line endings and UTF-8 without BOM. Neutralise CSV injection by prefixing `'` on string cells starting with `= + - @`. `run_report.json` is written with sorted keys.
- **Acceptance:** writing the same results twice gives an identical SHA-256.
- **Tests:** `tests/unit/test_writers.py` (determinism and injection).

### T-207 · Seeded sample/stress data generator (M, 1h)
- **Objective:** `bondpx gen-data --seed S --count N --out DIR` generates realistic random term sheets, market data, holidays and trades. This is the out-of-sample source (NM-4).
- **Files:** `src/bondpx/io/datagen.py`; outputs committed under `data/sample/` (seed 42, N = 2,000).
- **Steps:** use `numpy.random.Generator(PCG64(seed))`. Sample issue dates 2015–2026, tenors 0.5–30y, freq {0,1,2,4,12} with weights, all day counts, BDCs and stubs, EOM, 10% step-ups, 10% amortising, 15% callable, coupons 0–14%, and quotes of mixed kinds near fair value. Generate a sample Indian holiday calendar (fixed-date national holidays plus random weekdays; labelled SYNTHETIC). Trades come from a known demand model `ln Q = a + ε_true ln P + noise`, so the elasticity estimator can be validated (ε_true is recorded in a metadata JSON, **used only by tests**, never by the engine).
- **Acceptance:** the same seed gives byte-identical files; every generated term sheet passes validation; `--count 1000000` runs in under 60 s (stress data).
- **Pitfalls:** don't let the generator mirror the pricer's logic (no circular "expected price" fields). **Hidden dependency removed (review F-11):** the generator must not call the pricer, because the pricer is built later (T-307). `YIELD` quotes are drawn directly. `CLEAN_PRICE` quotes use a crude independent approximation, `100 + (coupon − y) × tenor × 0.8` clipped to [40, 160], which is attainable but deliberately not exact. `Z_SPREAD` quotes are drawn from [0, 400] bp. Calendars span the sample's full date range plus 2 years, and `valid_until` is set (see T-301).
- **Depends (corrected):** T-203, T-204, T-206.
- **Tests:** `tests/unit/test_datagen.py`.

---

## Phase 3: Python reference core (the source of truth)

> Every Phase 3 function is a **pure function** on ints, floats and models, written so it can be ported line-for-line to Rust in Phase 4.

### T-301 · Holiday calendar and business-day check (M, 0.4h)
- **Objective:** `Calendar(weekend: frozenset[int], holidays: frozenset[int], valid_until: int | None)` with `is_business_day(serial)`, `add_business_days(serial, n)` (n may be negative) and `business_days_between`.
- **Files:** `src/bondpx/conventions/calendar.py`.
- **Depends:** T-204.
- **Weekday numbering (fixed in review F-14):** ISO numbering with **Mon = 0 … Sun = 6**, the same as Python `date.weekday()`. Rust computes it as `(serial + 3).rem_euclid(7)`, because 1970-01-01 was a Thursday (= 3). Every interface (calendars.json, API) uses this numbering.
- **Calendar horizon (review F-13):** past `valid_until`, holidays are unknown. Dates beyond it are treated as weekends-only, and the result row gets the warning flag `W_CALENDAR_HORIZON` (a new `warnings` column). It is never a silent assumption.
- **Acceptance:** weekends follow the config; `add_business_days(Fri, 1) = Mon`; holidays are skipped. A calendar of all-holidays for > 366 consecutive days raises `ConventionError` (loop guard). A weekend set of all 7 days raises `ConventionError` at load time.
- **Tests:** `tests/unit/test_calendar.py`.

### T-302 · Business-day conventions (M, 0.3h)
- **Objective:** `adjust(serial, bdc, cal) -> serial` for the 5 conventions.
- **Files:** `src/bondpx/conventions/bdc.py`.
- **Depends:** T-301.
- **Acceptance:** MODIFIED_FOLLOWING rolls back when FOLLOWING would cross the month boundary (e.g. Sat 2026-01-31 → Fri 2026-01-30). MODIFIED_PRECEDING is the mirror case.
- **Tests:** a table-driven test with ≥ 12 cases including month-ends and holiday runs.

### T-303 · Day-count fractions (M, 1.5h)
- **Objective:** `year_fraction(d1, d2, dc, *, ref_start=None, ref_end=None, freq=None, is_maturity=False) -> float` and `day_count(d1, d2, dc) -> int` for all 8 conventions, exactly per SYSTEM_ARCHITECTURE §3.3.
- **Files:** `src/bondpx/conventions/daycount.py`.
- **Depends:** T-204.
- **Steps:** one private function per convention, dispatched from a dict. ICMA requires `ref_start`, `ref_end` and `freq`, else it raises `ConventionError`. ICMA for irregular (stub) periods splits the interval into notional regular periods stepping back from `ref_end` by 12/f months, summing `days_in_sub / (f × len_sub)`.
- **Output:** deterministic floats. **Acceptance:** all golden cases pass (T-701 provides the ISDA 2006 example table and QuantLib cross-checks); `yf(d, d) = 0`; additivity `yf(a,b) + yf(b,c) = yf(a,c)` holds for ACT/360, ACT/365F and ACT/ACT ISDA (property test).
- **Pitfalls:** 30/360 additivity does **not** hold in general, so don't assert it. ACT/ACT ISDA intervals can span several years. Feb-29 handling for 30E/360 ISDA uses `is_maturity`.
- **Tests:** `tests/unit/test_daycount.py`, `tests/golden/test_daycount_golden.py`, `tests/property/test_daycount_props.py`.

### T-304 · Schedule generator (M, 2h)
- **Objective:** `generate_schedule(ts: TermSheet, cal: Calendar) -> list[Period]` per SYSTEM_ARCHITECTURE §3.4.
- **Files:** `src/bondpx/schedule/generator.py`.
- **Depends:** T-302, T-303, T-203.
- **Steps:** 1) Zero-coupon gives a single period [issue, maturity]. 2) Generate backward from maturity (or from `penultimate_coupon_date` if given) with `add_months(-12/f × k)` **anchored on maturity** (never iterating on the previous result, which would drift EOM dates). 3) Apply `first_coupon_date`. 4) Stub rule. 5) Reference periods for ICMA: each stub gets its notional regular reference period. 6) Payment dates adjusted with `bdc` and the maturity with `maturity_bdc`. 7) Validate strictly increasing accrual dates and a positive period length.
- **Output:** `list[Period]`. **Acceptance:** invariants I-S1…I-S5 (TESTING_STRATEGY §3) hold for 10k random term sheets; golden schedules match QuantLib `Schedule` for 50 hand-picked cases.
- **Pitfalls:** anchoring drift (Aug 31 → Feb 28 → Aug 28 is the bug if you iterate); issue date equal to a coupon date (no stub); a stub shorter than one day; monthly frequency with EOM.
- **Tests:** `tests/unit/test_schedule.py`, `tests/golden/test_schedule_golden.py`, `tests/invariants/test_schedule_invariants.py`.

### T-305 · Cash-flow builder (M, 1h)
- **Objective:** `build_cashflows(ts, periods) -> list[Cashflow]`: coupons with step-ups and outstanding notional after amortisation, plus principal flows.
- **Files:** `src/bondpx/pricing/cashflows.py`.
- **Depends:** T-304.
- **Steps:** per SYSTEM_ARCHITECTURE §3.5. ICMA regular periods use `rate/f` exactly (no day-count call), so regular coupons are exact. An amortisation date that falls inside a period reduces the notional from the **next** period (documented). Amortisation dates must coincide with schedule dates, else `ScheduleError` (documented simplification).
- **Acceptance:** Σ principal = face; a bullet bond has exactly one principal flow; coupon amounts are ≥ 0.
- **Tests:** `tests/unit/test_cashflows.py`, plus invariants I-C1…I-C3.

### T-306 · Settlement and accrued interest (M, 1h)
- **Objective:** `settlement_date(as_of, ts, cal)`, `locate(settle, periods) -> (idx_next, prev, next)` and `accrued_interest(ts, periods, settle, cal) -> float`, including ex-coupon (record date) handling.
- **Files:** `src/bondpx/pricing/accrued.py`.
- **Depends:** T-305.
- **Steps (boundary rules made exact in review F-08):**
  1. `settlement_date`: if `as_of` is not a business day, first roll it forward (FOLLOWING), then add `settlement_lag` business days. An explicit `settlement_date` is used as given, but must be a business day (else `E_VALIDATION`).
  2. settle ≥ maturity raises `E_SETTLED_AFTER_MATURITY`. **settle < issue raises `E_VALIDATION` ("pre-issue settlement unsupported").** The earlier "clamp" rule was removed because it produced `w > 1` and undefined accrual.
  3. `locate`: `prev` = the last accrual date ≤ settle, `next` = the first accrual date > settle. **When settle equals a coupon date, that coupon belongs to the seller**: accrued = 0 and the flow is excluded.
  4. Ex-coupon: `ex_date = add_business_days(pay_date(next), −record_days)`. The bond is ex-coupon iff `record_days > 0` and `settle ≥ ex_date` (inclusive). Then accrued = −coupon × yf(settle, next)/yf(prev, next), and the next coupon is excluded from the buyer's flows.
  5. Amortising bonds: accrued uses the outstanding notional of the current period.
- **Acceptance:** AI = 0 on a coupon date; AI is continuous and increasing within a period (except at the ex-date jump); AI on the day before a coupon date is ≈ the full coupon; each rule in steps 1–4 has a dedicated boundary test (the day before, on, and after).
- **Tests:** `tests/unit/test_accrued.py`, invariants I-P2 and I-P3.

### T-307 · Price from yield (M, 1.5h)
- **Objective:** `price_from_yield(ts, periods, cfs, settle, y, cal) -> PriceResult(clean, dirty, accrued, prev, next, w)` per SYSTEM_ARCHITECTURE §3.6, covering **both discounting conventions** (`STREET` and `YF_COMPOUND`, added in review F-09), the simple last period and zero-coupon bonds.
- **Files:** `src/bondpx/pricing/pricer.py`.
- **Depends:** T-306.
- **Steps:** compute the exponent `e_i` per §3.6 (STREET: `w + Σ L_k` with stub-aware period lengths; YF_COMPOUND: `yf(settle, pay_i) × yield_frequency`), then the discounted sum in **fixed index order**. **Prices are per 100 of current outstanding notional** (scale by 100/outstanding at settle). This matters for amortising bonds; review F-10.
- **Acceptance:** a bond priced at a yield equal to its coupon on a coupon date (regular schedule, ICMA, STREET) gives clean = 100 ± 1e-10. Golden values: **`YF_COMPOUND` vs QuantLib** `BondFunctions.cleanPrice` (Compounded, same frequency, same day counter) within 1e-8 for 200 cases. **`STREET` vs QuantLib** only for ACT/ACT ICMA and 30/360 regular schedules, where the two definitions coincide, plus ≥ 5 hand-worked STREET examples with stubs.
- **Pitfalls:** y ≤ −yield_frequency makes the base non-positive, so return `E_VALIDATION`. Comparing STREET against QuantLib for ACT/365F would *falsely fail*, because QuantLib uses year-fraction exponents (this was the original plan's bug, F-09).
- **Tests:** `tests/unit/test_pricer.py`, `tests/golden/test_price_golden.py`.

### T-308 · Analytic derivatives (M, 0.75h)
- **Objective:** `dprice_dy` and `d2price_dy2` (closed form), shared by the solver and risk code.
- **Files:** `src/bondpx/pricing/pricer.py` (same module).
- **Depends:** T-307.
- **Acceptance:** they agree with central finite differences (h = 1e-6) to a relative 1e-6 over 5k random bonds (property test). This must hold for **every** pricing branch: STREET, YF_COMPOUND, simple last period and zero-coupon. A derivative missing for one branch would silently degrade Newton to Brent.
- **Tests:** `tests/property/test_derivatives.py`.

### T-309 · Yield solver (Newton + Brent) (M, 1.25h)
- **Objective:** `yield_from_price(..., price, price_type) -> YieldResult(y, iterations, method)` per §3.8.
- **Files:** `src/bondpx/pricing/solver.py` (`newton`, `brent` as generic deterministic functions).
- **Depends:** T-308.
- **Steps:** Brent is a textbook implementation (Brent 1973 / Numerical Recipes `zbrent` structure), with the bracket check raising `SolverError` with context.
- **Acceptance:** round trip `price → yield → price` within 1e-10 for 10k random bonds and yields in [−2%, 40%]; prices outside the attainable range raise `E_SOLVER_NO_CONVERGENCE` and never return garbage.
- **Pitfalls:** deep-discount long zeros (flat derivative); price ≈ 0; Newton oscillation; negative yields.
- **Tests:** `tests/unit/test_solver.py`, invariant I-P4, plus an adversarial set (T-707).

### T-310 · Risk analytics (M, 0.75h)
- **Objective:** `analytics(...) -> Analytics(macaulay, modified, convexity, dv01, yield_elasticity)` per §3.9.
- **Files:** `src/bondpx/pricing/risk.py`.
- **Depends:** T-308.
- **Acceptance:** a zero-coupon's Macaulay duration = time to maturity (street convention, 1e-12); modified < Macaulay for y > 0; convexity > 0 for option-free bonds; elasticity = −D_mod·y identically.
- **Tests:** `tests/unit/test_risk.py`, invariants I-R1…I-R3.

### T-311 · Callable: yield-to-call and yield-to-worst (S, 1h)
- **Objective:** `ytw(...) -> (ytw, ytw_date, list[(call_date, y)])`.
- **Files:** `src/bondpx/pricing/callable.py`.
- **Depends:** T-309.
- **Steps:** for each future call date, truncate the cash flows at the call date, replace the principal with the call price × outstanding/100, and solve. Include maturity. Take the minimum; ties go to the earliest date (deterministic).
- **Acceptance:** with no calls, YTW = YTM; with a call at 100 on a premium bond, YTW ≤ YTM.
- **Tests:** `tests/unit/test_callable.py`, invariant I-P6.

### T-312 · Zero curve and interpolation (S, 1h)
- **Objective:** `ZeroCurve(t: tuple[float], z: tuple[float], method)` with `zero(t)`, `df(t)` and `forward(t1,t2)`; linear-zero and log-linear-DF interpolation; flat extrapolation.
- **Files:** `src/bondpx/curves/curve.py`, `src/bondpx/curves/interpolation.py`.
- **Depends:** T-204.
- **Acceptance:** DF(0) = 1; DF is monotone non-increasing when zero rates ≥ 0; the curve reproduces its pillars exactly; binary search uses `bisect` (O(log n)).
- **Tests:** `tests/unit/test_curve.py`.

### T-313 · Bootstrap from par yields (S, 1.5h)
- **Objective:** `bootstrap_par(curve_spec, as_of) -> ZeroCurve`, per §3.7.
- **Files:** `src/bondpx/curves/bootstrap.py`.
- **Depends:** T-312, T-309 (reuses `brent`).
- **Steps:** pillars ≤ 1y are treated as zero-coupon money-market (simple → continuous). Beyond 1y, a synthetic semi-annual par bond reprices to 100 by solving that pillar's zero rate with all earlier pillars fixed.
- **Acceptance:** every input par bond reprices to 100 within 1e-10; `max_reprice_error` is reported.
- **Pitfalls:** unsorted or duplicate tenors are validation errors; inverted curves are allowed.
- **Tests:** `tests/unit/test_bootstrap.py`, `tests/golden/test_bootstrap_golden.py` (QuantLib `PiecewiseLinearZero` comparison, loose tolerance 1e-6 because the interpolation conventions differ; documented).

### T-314 · Curve pricing and Z-spread (S, 1h)
- **Objective:** `price_on_curve(cfs, settle, curve, z) -> dirty` and `z_spread(price, ...)` (Brent on [−0.2, 2.0]).
- **Files:** `src/bondpx/analytics/spreads.py`.
- **Depends:** T-313, T-306.
- **Time origin (fixed in review F-19):** curve times are ACT/365F from the curve's `as_of`. The dirty price is the value **at settlement**: `P = Σ CF_i · DF(t_pay_i) · e^{−z (t_pay_i − t_settle)} / DF(t_settle)`. Discounting to `as_of` instead would be wrong by the forward from as_of to settle. Cash flows paid on or before settle are excluded.
- **Acceptance:** round trip `z → price → z` within 1e-10; Z = 0 reproduces the curve price.
- **Tests:** `tests/unit/test_spreads.py`.

### T-315 · G-spread and I-spread (S, 0.4h)
- **Objective:** G-spread = YTM − benchmark par yield interpolated at the bond's maturity; I-spread = YTM − zero rate (converted to the bond's compounding) at maturity.
- **Files:** `src/bondpx/analytics/spreads.py`.
- **Acceptance:** a benchmark bond on its own curve has G-spread ≈ 0 (≤ 1e-8). G-spread is defined only when the curve was supplied as `PAR_YIELDS`; otherwise the column is empty with warning `W_NO_PAR_CURVE` (review F-19).
- **Tests:** extend `tests/unit/test_spreads.py`.

### T-316 · Effective duration/convexity (S, 0.4h)
- **Objective:** bump-and-reprice ±1 bp on the yield (callable: through the YTW path) or a parallel curve shift.
- **Files:** `src/bondpx/pricing/risk.py`.
- **Acceptance:** for option-free bonds, effective duration matches modified duration within 1e-6.

### T-317 · Empirical demand elasticity (M, 1.5h). *Promoted from S in review F-16: FR-7 names it explicitly, and T-505 (M) consumes it*
- **Objective:** `estimate_demand_elasticity(trades, group_by) -> list[ElasticityBucket]` per §3.9 (log-log OLS with HC1 standard errors).
- **Files:** `src/bondpx/analytics/elasticity.py`.
- **Depends:** T-205.
- **Steps:** build the design matrix [1, ln P, bucket dummies (drop one)]; β = lstsq; residuals; HC1 covariance = (n/(n−k)) (XᵀX)⁻¹ Xᵀ diag(e²) X (XᵀX)⁻¹; CI = β ± 1.96·se; R².
- **Acceptance:** on generator data with known ε_true, the 95% CI covers ε_true in ≥ 93 of 100 **fixed** seeds (calibration test, marked `slow`; fixed seeds make it deterministic, not flaky); buckets with n < 30 are flagged `sufficient=false`; a singular design matrix (e.g. a single unique price) gives a clean error; non-positive prices or quantities are rejected before `ln`.
- **Honesty note for SUBMISSION:** log-log OLS on trade prints identifies a *correlation*, not a causal demand curve (simultaneity of supply and demand). State this limitation explicitly.
- **Tests:** `tests/unit/test_elasticity.py`, `tests/property/test_elasticity_calibration.py`.

---

## Phase 4: Rust core (port plus speed)

> Rule for every Phase 4 task: **port the Python function line-for-line** (same branch structure, same operation order). Each task ends with a parity test against the Python reference (T-704 harness).

> **Scope boundary (clarified in review F-18):** bootstrapping (T-313), G/I spreads (T-315) and demand elasticity (T-317) stay **Python-only**, because they are not on the per-bond hot path. Rust receives an already-bootstrapped curve as pillar arrays `(t[], z[], method)`.

### T-401 · Core types and error enum (M, 0.5h)
- **Files:** `src/bondpx_core/src/types.rs` (`TermSheetC`, `Period`, `Cashflow`, `PriceOut`), `error.rs` (`CoreError` with variants mapping 1:1 to the error codes, `impl From<CoreError> for PyErr`).
- **Depends:** T-202. **Acceptance:** `cargo test` compiles; the error mapping unit test passes.

### T-402 · Dates (M, 0.5h)
- **Files:** `date.rs`: `days_from_civil`, `civil_from_days`, `is_leap`, `days_in_month`, `add_months(eom)`, `is_month_end`.
- **Depends:** T-401. **Acceptance:** Rust unit tests mirror T-204, plus a parity test on 100k random dates vs Python.

### T-403 · Calendar and BDC (M, 0.5h)
- **Files:** `calendar.rs` (sorted `Vec<i32>`, `binary_search`), `bdc.rs`.
- **Depends:** T-402. **Acceptance:** parity with T-301/T-302 over randomised dates and calendars.

### T-404 · Day counts (M, 1h)
- **Files:** `daycount.rs`.
- **Depends:** T-402. **Acceptance:** exact parity (bit-identical expected, since these are integer day counts divided by constants) with T-303 on 200k random pairs × 8 conventions.

### T-405 · Schedule (M, 1.25h)
- **Files:** `schedule.rs`.
- **Depends:** T-403, T-404. **Acceptance:** exact date parity with T-304 on 20k generated term sheets.

### T-406 · Cash flows and accrued (M, 1h)
- **Files:** `cashflow.rs`.
- **Depends:** T-405. **Acceptance:** amounts parity ≤ 1e-12; accrued parity ≤ 1e-12.

### T-407 · Pricer and derivatives (M, 1h)
- **Files:** `pricer.rs`.
- **Depends:** T-406. **Acceptance:** price parity ≤ 1e-9 per 100 face.

### T-408 · Solvers (M, 1h)
- **Files:** `solver.rs` (`newton`, `brent`, generic over `FnMut(f64)->f64`).
- **Depends:** T-407. **Acceptance:** yield parity ≤ 1e-10 and the same `method` chosen. Iteration counts must be equal in ≥ 99.9% of cases and never differ by more than 1. Requiring exact equality would be flaky, because a last-ulp difference in `pow` between libm builds can flip a stopping test (review F-20). Any mismatch is reported.

### T-409 · Risk (M, 0.5h)
- **Files:** `risk.rs`. **Depends:** T-408. **Acceptance:** parity ≤ 1e-9.

### T-410 · Curve, Z-spread, YTW (S, 1.5h)
- **Files:** `curve.rs`, plus YTW in `solver.rs`. **Depends:** T-408, T-312…T-314, T-311. **Acceptance:** parity ≤ 1e-9. *(This task is dropped at the cut line if behind schedule. Until it lands, capability routing in T-503 sends callable bonds and `Z_SPREAD`-quoted bonds to the Python backend.)*

### T-411 · Batch kernel with rayon (M, 1.25h)
- **Objective:** `price_batch(cols) -> out cols` over the CSR layout of DATABASE_DESIGN §4.2.
- **Files:** `batch.rs`.
- **Depends:** T-409.
- **Steps:**
  1. **Validate the whole input layout before any parallel work (review F-21):** every array has its expected length; CSR offsets start at 0, are non-decreasing, and end at the data length; every enum code is within range; `calendar_idx`/`curve_idx` are in bounds. Any violation becomes a whole-batch `ValueError` naming the array. This is defence in depth: the arrays come from our own marshaller, but the FFI function is public.
  2. Zero-copy read-only slices from numpy. Arrays must be C-contiguous: the marshaller guarantees it with `np.ascontiguousarray`, and Rust rejects non-contiguous input instead of panicking.
  3. `out` is pre-allocated; `(0..n).into_par_iter().map(|i| price_one(i)).collect_into_vec(&mut tmp)`, then scatter in index order.
  4. Thread pool: built **once** per distinct thread count and cached in a `OnceLock`/`Mutex<HashMap>`. It isn't rebuilt per call, which costs milliseconds, and the global pool is never mutated. The count comes from `BONDPX_THREADS`, clamped to [1, 256].
  5. Per-row `Result` goes to the status code and message.
- **Acceptance:** results are identical for 1, 2 and 8 threads (determinism test T-705); a single bad row doesn't affect the others; n = 0 returns empty arrays.
- **Pitfalls:** never panic across the FFI boundary: wrap each item in `catch_unwind` and map to `E_INTERNAL`. Never index with unchecked `get_unchecked`; bounds checks are cheap compared with `pow`.

### T-412 · PyO3 bindings (M, 1h)
- **Files:** `ffi.rs`, `lib.rs`. Expose the functions in API_SPECIFICATION "Rust FFI surface". Use `py.allow_threads` for batch calls.
- **Depends:** T-411. **Acceptance:** callable from Python; wrong dtypes raise `TypeError` with the array name.

### T-413 · Register the Rust backend (M, 0.4h)
- **Files:** `src/bondpx/engine/backend.py`, which **already exists from T-503** with the Python backend only. This task adds the `rust` branch. With `auto`, use rust if `_core` imports, else python plus a warning log. With an explicit `rust` and the core missing, raise `BackendError`. The Rust backend declares its **capabilities** (`{"callable": bool, "curve": bool}`) and these feed T-503's capability routing.
- **Depends:** T-412, T-503. *(Review F-03: originally the façade depended on this Rust task, so nothing end-to-end could work before Rust was finished. That dependency has been inverted.)*
- **Acceptance:** unit tests for all three branches (monkeypatched import) plus the capability routing test.

---

## Phase 5: Engine and interfaces

### T-501 · Marshalling (models ↔ columnar arrays) (M, 1h)
- **Files:** `src/bondpx/engine/marshal.py` (`to_columns(list[TermSheet], calendars, market) -> dict[str, np.ndarray]`, `from_columns(out) -> list[PricingResult]`).
- **Depends:** T-203, T-201. **Acceptance:** round trip preserves all fields; the CSR offsets are monotone; dtypes match §4.2 exactly.

### T-502 · Python batch backend (M, 0.5h)
- **Files:** `src/bondpx/engine/batch.py`: same contract as the Rust `price_batch` (consumes the same columns), so the backends can be swapped.
- **Depends:** T-501, Phase 3. **Acceptance:** status/error semantics are identical to Rust.

### T-503 · Engine façade (M, 1h)
- **Files:** `src/bondpx/engine/facade.py` (`Engine` class per API_SPECIFICATION "Library API"), re-exported in `__init__.py`; `src/bondpx/engine/backend.py` (a `Backend` protocol + `PythonBackend` + `get_backend()` supporting `python`/`auto`; Rust is added in T-413).
- **Depends:** T-502. *(Not T-413; see review F-03.)*
- **Capability routing (review F-03/F-18):** before dispatch, the façade partitions rows by what the chosen backend supports (e.g. callable or curve-quoted rows go to Python if Rust lacks those capabilities), runs each partition, and **merges results back in input order**. The `backend` column records which backend priced each row.
- **Quote dispatch:** CLEAN/DIRTY price → yield → analytics; YIELD → price → analytics; Z_SPREAD → curve price → yield → analytics. Missing quote → `E_MARKET_MISSING_QUOTE`; Z_SPREAD without a curve → `E_MARKET_CURVE`.
- **Acceptance:** each method works with the Python backend now and with Rust after T-413; the routing + merge preserves order (test with interleaved callable and plain bonds).

### T-504 · CLI commands (M, 1h)
- **Files:** `src/bondpx/cli.py` (Typer): `run`, `price`, `yield`, `schedule`, `bench`, `serve`, `gen-data`. `pyproject` `[project.scripts] bondpx = "bondpx.cli:app"`.
- **Depends:** T-503, T-207. **Acceptance:** `bondpx --help` lists all commands; the exit code is non-zero on fatal errors and 0 when only some rows error (documented).

### T-505 · `bondpx run`, the end-to-end pipeline (M, 1h)
- **Objective:** Load sample data → validate → price batch (backend `auto`) → **if Rust is active**, also price a deterministic 200-bond subsample (the first 200 by `bond_id` sort) with Python and assert parity (self-check; skipped with a logged notice when only Python is available) → elasticity → write outputs → print a summary table and the `run_report.json` path.
- **Depends:** T-504, T-206, T-317.
- **Exit code policy:** 0 = all rows OK or only row-level errors (counts are printed); 2 = input file unreadable or schema-level failure; 3 = self-parity check failed (this must never ship).
- **Acceptance:** finishes in < 20 s on 2,000 bonds in the container; outputs match DATABASE_DESIGN §3; the summary prints throughput; the output directory is created if missing; existing output files are overwritten atomically (write to a temp file, then `os.replace`), so a crash never leaves a half-written `results.csv`.
- **Pitfalls:** the run must not need the network.

### T-506 · FastAPI app and middleware (M, 0.75h)
- **Files:** `src/bondpx/api/app.py` (app factory `create_app()`), request-id middleware, body-size limit, optional API-key dependency, JSON logging of requests.
- **Depends:** T-106, T-503.
- **Concurrency and safety requirements (review F-22/F-23):**
  1. CPU-bound routes are declared with plain `def` (not `async def`), so FastAPI runs them in its threadpool and they don't block the event loop. The Rust backend releases the GIL; the Python backend doesn't, so the batch limit for `backend=python` is capped at 10,000.
  2. The body-size limit is enforced on the **streamed** body, not only on `Content-Length`, which chunked requests can omit. Exceeding it returns 413.
  3. Per-request compute timeout (`BONDPX_REQUEST_TIMEOUT_S`, default 30), returning 503 with `E_TIMEOUT`.
  4. The incoming `X-Request-ID` is accepted only if it matches `^[A-Za-z0-9-]{1,64}$`, otherwise it is replaced. This prevents log injection.
  5. No CORS middleware: same-origin only, documented. `/docs` and `/openapi.json` stay public even with an API key; this is documented, since they contain no data.
  6. uvicorn runs with `--limit-concurrency 64` and `--timeout-keep-alive 5`.
- **Acceptance:** `/health` returns 200; with an API key set, `/v1/version` without the header returns 401; a chunked oversized body returns 413; a bad request id is replaced.

### T-507 · API schemas and routes 1–9 (M, 2h)
- **Files:** `src/bondpx/api/schemas.py`, `routes.py`, implementing API_SPECIFICATION endpoints 1–9.
- **Depends:** T-503, T-506. **Acceptance:** response bodies match the spec exactly (snapshot tests); OpenAPI renders at `/docs`.

### T-508 · Routes 10–11 (S, 0.5h)
- **Depends:** T-313, T-317, T-507. **Acceptance:** per spec.

### T-509 · RFC 7807 error handlers (M, 0.5h)
- **Files:** `src/bondpx/api/errors.py`: map `BondPxError` subclasses and pydantic `RequestValidationError` to problem+json with `code`. Unknown exceptions return 500 with `E_INTERNAL` and no stack trace in the body.
- **Depends:** T-507. **Acceptance:** API tests (T-706) cover each code.

---

## Phase 6: Security hardening (proportionate)

### T-601 · Input limits and validation audit (M, 0.5h)
- **Objective:** Enforce `BONDPX_MAX_BATCH` and body size; dates within 1900–2200 (already in T-203; verify); **list-length caps (review F-23):** `coupon_steps` ≤ 600, `calls` ≤ 600, `amortization` ≤ 600, curve pillars ≤ 200, holidays per calendar ≤ 100,000, string fields ≤ 256 chars. Also cap the schedule length (≤ 12 × 100 periods = 100y monthly) to prevent CPU or memory blow-up from a single hostile term sheet.
- **Depends:** T-203, T-205, T-506.
- **Acceptance:** tests for 413 and 422 at each limit (at the limit passes, limit + 1 fails).

### T-602 · Container hardening (M, 0.3h)
- **Objective:** Non-root `USER app` (fixed UID 10001); `/app/out` created in the Dockerfile and owned by `app`; read-only filesystem compatible (writes only to `/app/out`, with `/tmp` as tmpfs); no compilers in the runtime image; `HEALTHCHECK` for `serve` mode.
- **Depends:** T-103.
- **Acceptance:** `docker run --read-only --tmpfs /tmp -v out:/app/out bondpx bondpx run` succeeds; `docker run bondpx id -u` prints 10001.

### T-603 · Dependency audit (S, 0.3h)
- **Objective:** `pip-audit` (against `uv export`) and `cargo audit` in the test stage and CI. `cargo audit` runs in CI only, to save container build time.
- **Acceptance:** no known high-severity vulnerabilities, or documented exceptions.

### T-604 · Supply-chain and secrets checks (M, 0.3h). *Added in review F-24*
- **Objective:** Make sure the public repo and image are clean and reproducible.
- **Steps:** 1) `gitleaks detect` over the full git history (local pre-commit hook plus a CI job). 2) `uv sync --frozen` / `cargo build --locked` everywhere (a lockfile drift fails the build). 3) Python deps installed with `--require-hashes` in Docker. 4) GitHub Actions pinned by commit SHA. 5) Docker base images pinned by digest. 6) Nothing in `data/sample` derived from real or proprietary data.
- **Depends:** T-002, T-103.
- **Acceptance:** all checks pass in CI; the README states the reproducibility guarantees.

---

## Phase 7: Testing (cross-cutting; strategy in TESTING_STRATEGY.md)

### T-701 · Golden test fixtures (M, 2h)
- **Objective:** Cross-validated expected values for day counts, schedules, prices, yields and durations.
- **Files:** `tests/golden/build_golden.py` (uses QuantLib, run manually, **writes** `tests/fixtures/golden/*.json` with provenance metadata: QuantLib version, settings), `tests/golden/test_*_golden.py` (reads the JSON only, so CI/Docker don't need QuantLib).
- **Depends:** T-303…T-310.
- **Steps:**
  1. **Convention mapping table (review F-25)**, written in `build_golden.py`: `THIRTY_360_US` → `ql.Thirty360(ql.Thirty360.BondBasis)`; `THIRTY_E_360` → `ql.Thirty360(ql.Thirty360.European)`; `THIRTY_E_360_ISDA` → `ql.Thirty360(ql.Thirty360.ISDA, terminationDate)`; `ACT_360` → `ql.Actual360()`; `ACT_365F` → `ql.Actual365Fixed()`; `ACT_ACT_ISDA` → `ql.ActualActual(ql.ActualActual.ISDA)`; `ACT_ACT_ICMA` → `ql.ActualActual(ql.ActualActual.ISMA, schedule)`. BDCs and `DateGeneration.Backward/Forward` map to stub rules. **Verify each mapping against the QuantLib docs for the pinned version**; the enum names have changed across releases.
  2. **`ACT_365_IN` has no QuantLib equivalent.** Its golden cases are hand-computed, ≥ 6 cases covering periods with and without Feb 29, with the arithmetic shown in the fixture's `note` field.
  3. Price golden cases use `YF_COMPOUND` against QuantLib. STREET is compared only where the definitions coincide (see T-307), plus hand-worked examples.
  4. Include the ISDA 2006 published day-count examples transcribed by hand, plus ≥ 1 textbook bond example worked by hand in the test docstring.
  5. The fixture generator uses its **own** seed range (2000–2009), separate from test/eval seeds.
- **Acceptance:** all golden tests pass at the stated tolerances. Any discrepancy is investigated and either fixed or documented as a convention difference (log AI-caused ones in T-003).
- **Pitfalls:** the golden values must come from an independent implementation (QuantLib), **never from bondpx itself**, otherwise they are circular.

### T-702 · Property-based and invariant tests (M, 2h)
- **Files:** `tests/property/*.py`, `tests/invariants/*.py`, covering invariants I-S*, I-C*, I-P*, I-R* listed in TESTING_STRATEGY §3, using hypothesis strategies built on the datagen distributions.
- **Depends:** Phase 3. **Acceptance:** 0 failures at `max_examples=500`; the CI profile uses 200.

### T-703 · Adversarial input suite (M, 1h)
- **Files:** `tests/invariants/test_adversarial.py`: settlement on or after maturity, settlement before issue, the day before maturity, 1-day stubs, Feb-29 maturities, all-holiday weeks, 0% and 50% coupons, yields −1%/+100%, prices 0.01/10000, 50-year bonds, monthly bonds, duplicate IDs, NaN/inf in inputs, empty batch, a 1-row batch.
  **Added in review (F-26):** settle exactly on a coupon date; settle exactly on the ex-date and one day before; `as_of` on a holiday; settlement lag crossing a year end and a holiday run; dates beyond `calendar.valid_until` (warning present); maturity on a holiday with PRECEDING (pay date must stay after the previous pay date, else `E_SCHEDULE`); amortisation date not on a schedule date; a call date before settlement (ignored) and on settlement; a zero-coupon with freq 0 and a coupon > 0 (rejected); an unknown CSV column; a CSV with a BOM and CRLF; `face_value` = 1e12; output never contains `-0.0000000000`; step-up date equal to a coupon date; EOM with Feb maturity in a leap year; **pricing an amortising bond after partial redemption (price per 100 outstanding)**.
- **Acceptance:** each case either produces a correct value or the documented error code. No crash, no NaN in OK rows.

### T-704 · Python↔Rust parity harness (M, 1h)
- **Files:** `tests/parity/test_parity.py`: 20k generated bonds (seeds 1–5) through both backends, compared per TESTING_STRATEGY §4 tolerances; reports the max abs diff per column.
- **Depends:** T-412, T-413, T-502. **Acceptance:** all columns within tolerance and status codes identical. Runs with `BONDPX_REQUIRE_RUST=1` in CI and Docker, so a missing extension **fails** instead of skipping (review F-17). Parity coverage includes every enum value of day count, BDC, stub and yield convention; the test asserts each appears ≥ 50 times in the generated set.

### T-705 · Determinism tests (M, 0.5h)
- **Files:** `tests/invariants/test_determinism.py`: same input twice per backend → identical SHA-256 of `results.csv`; Rust with 1/2/8 threads → identical; shuffled input order → same per-bond results.
- **Acceptance:** pass.

### T-706 · API tests (M, 1h)
- **Files:** `tests/api/test_routes.py` (httpx `TestClient`): happy path per endpoint, every error code, 401/413/422, request-id echo, OpenAPI schema loads.
- **Acceptance:** pass; every endpoint has ≥ 1 success and ≥ 1 failure test.

### T-707 · Solver stress (S, 0.5h)
- **Objective:** 100k random (bond, price) pairs including adversarial ranges; assert convergence or a clean error, and count method usage (Newton vs Brent).
- **Acceptance:** 0 hangs (per-test timeout), 0 wrong results on round trip.

### T-708 · End-to-end test (M, 0.5h)
- **Files:** `tests/e2e/test_run.py`: invoke `bondpx run` on `data/sample` via subprocess and assert the files exist, the schema columns match, `n_ok + n_error = n_bonds`, and the self-parity check passed. Also a shell test of `make run` in CI (T-904). Also run on a fresh out-of-sample set (`gen-data --seed 1000`) to prove nothing is tuned to the committed sample.

### T-709 · FFI robustness tests (M, 0.5h). *Added in review F-21*
- **Files:** `tests/parity/test_ffi_robustness.py`, plus a `proptest` in `batch.rs` (dev-dependency).
- **Cases:** wrong dtype, non-contiguous array, wrong length, offsets not monotone, last offset ≠ data length, enum code out of range, index out of bounds, n = 0, and a row that triggers an internal panic (a test-only feature flag).
- **Depends:** T-411, T-412.
- **Acceptance:** each case raises a Python exception or a per-row `E_INTERNAL`. **The process never aborts** (segfault or panic abort).

### T-710 · API concurrency test (M, 0.4h). *Added in review F-22*
- **Files:** `tests/api/test_concurrency.py`: send 32 parallel `/v1/batch/price` requests (threads + TestClient, or a live uvicorn on an ephemeral port) and compare with sequential results.
- **Depends:** T-507, T-413.
- **Acceptance:** results are identical to sequential, there are no exceptions, and `/health` responds within 1 s while the batches run (proves the event loop isn't blocked).

### T-711 · Repository hygiene tests (M, 0.2h). *Added in review F-27*
- **Files:** `tests/unit/test_hygiene.py`: (a) no module under `src/` imports from `tests` or reads `tests/fixtures` (AST scan), which proves there are no lookup tables of answers; (b) `bondpx run` makes no network connections (`socket.socket.connect` monkeypatched to raise); (c) `codes.rs` is in sync (T-202).
- **Acceptance:** pass.

---

## Phase 8: Performance

### T-801 · Benchmark runner (M, 1h)
- **Files:** `src/bondpx/bench/runner.py`, `bondpx bench --n 10000,100000,1000000 --backend both --repeat 5`.
- **Steps:** warm-up 1 run, then measure with `time.perf_counter_ns`. Report throughput (bonds/s), per-bond latency p50/p95/p99 (single-bond API path, 10k calls), Rust 1-thread vs N-thread scaling, and the Rust/Python speedup. **Break the batch time into phases** (validate, marshal, kernel, unmarshal, write; review F-28), because a fast kernel hidden behind slow Python marshalling would make the headline speedup misleading. Report mean ± 95% CI over repeats (the scoring asks for "statistically validated" numbers). Use benchmark data from seed 3000 (not the sample). Write `benchmarks/report.json` and print a markdown table.
- **Depends:** T-505, T-413.
- **Acceptance:** the table goes straight into SUBMISSION §6 with environment details (CPU model, cores, RAM, OS, Docker or not). The Python 1M-bond run is skipped or extrapolated (stated explicitly) if it would take more than 5 minutes.

### T-802 · Profile and optimise (S, 1.5h)
- **Objective:** Profile the batch path (`py-spy` for Python, `cargo flamegraph` optional) and fix the top 2 hotspots. Likely candidates: pydantic validation on the batch path (add a columnar validation fast path), per-bond schedule allocation (reuse buffers), and `powf` in loops (incremental discount factor `v^(i−1+w)` = `v^w · v^(i−1)` **only if parity holds**; otherwise keep it).
- **Acceptance:** a documented before/after in `benchmarks/README.md`; parity and determinism tests still green.

### T-803 · Schedule cache (C, 0.75h)
- **Objective:** Memoise schedules by convention-tuple hash in batch mode (SYSTEM_ARCHITECTURE §11).
- **Acceptance:** a measurable speedup on data with repeated structures; results identical.

---

## Phase 9: Deployment and CI

### T-901 · Final Dockerfile (M, 0.75h)
- **Objective:** Production multi-stage per DEPLOYMENT_PLAN §2, with `runtime` (default) and `test` targets.
- **Depends:** T-505, T-602, T-604, T-413.
- **Acceptance:** `docker build .` gives a runtime image under 250 MB; `docker build --target test .` runs the full test suite.

### T-902 · README one-command section (M, 0.25h)
- **Objective:** Put `make run` (and the raw `docker build ... && docker run ...` equivalent for machines without make) at the top of the README.

### T-903 · Cold-build timing re-verification (M, 0.25h)
- **Objective:** Re-run `scripts/time_cold_build.sh` on the final tree and record the numbers in DEPLOYMENT_PLAN §6 and SUBMISSION §6.
- **Acceptance:** build + run < 180 s cold, with ≥ 30 s headroom.

### T-904 · GitHub Actions CI (S, 0.75h)
- **Files:** `.github/workflows/ci.yml`: jobs `lint` (ruff, mypy, clippy), `test` (cargo test plus the docker test target with `BONDPX_REQUIRE_RUST=1`, `HYPOTHESIS_PROFILE=ci`), `e2e` (`make run` with a timer failing if > 180 s, **with no Docker layer cache**, to mimic the grader), `audit` (pip-audit, cargo audit, gitleaks). Actions are pinned by commit SHA. CI only runs on push and PR; it never pushes commits, so it can't violate the freeze.
- **Acceptance:** green on `main` before the freeze.

---

## Phase 10: Documentation and submission

### T-1001 · README.md (M, 1h)
- **Content:** one-command run; what it does; an architecture diagram (from SYSTEM_ARCHITECTURE §1); execution flow; CLI/API usage; supported conventions table; test/bench commands; repo map; dev setup (Windows notes).
- **Acceptance:** a fresh clone, following only the README, runs successfully.

### T-1002 · SUBMISSION.md draft (M, 1.5h)
- **Objective:** Follow the PDF template exactly: header fields plus sections 1–8. Pull numbers from `benchmarks/report.json` and invariants from TESTING_STRATEGY. State assumptions A1–A6 and the Q1 interpretation.
- **Acceptance:** ≤ 800 words (enforced by T-1003); every number traceable to a generated report.

### T-1003 · Word-count guard (M, 0.2h)
- **Files:** `scripts/check_submission_wordcount.py`, `tests/unit/test_submission_doc.py` (counts words, excluding the header block and code fences, and fails if > 800; checks all 8 section headings exist).
- **`--final` mode (review F-29):** also fails if any placeholder remains (`[Full Name]`, `TBD`, `<…>`, `TODO`), if the commit hash field isn't 7–40 hex chars, or if any number in §6 doesn't appear in `benchmarks/report.json`. Run it in T-1006.
- **Word-count definition:** whitespace-separated tokens in the body, **including** tables (graders may count them), excluding the header block and fenced code. Aim for ≤ 760 to leave margin for a different counting method.

### T-1004 · AI audit log finalisation (M, 0.3h)
- **Objective:** Move the best 1–2 entries from `docs/AI_AUDIT_LOG.md` into SUBMISSION §8 with diagnosis and fix commit links. List the tools used (Claude Code / Claude models, plus any others actually used).

### T-1005 · Defence prep sheet (S, 1h)
- **Files:** `docs/DEFENSE_NOTES.md`: likely questions with answers (why f64 not Decimal; why Newton+Brent; ICMA stubs; determinism under rayon; 10× bottlenecks; how to add a new day count live: one Python function, one Rust function, one enum code, regenerate `codes.rs`, add a golden case).
- **Acceptance:** you can explain every module without notes (Scoring pillar 4 = 20%).

### T-1006 · Freeze and submit (M, 0.3h). **Deadline Sun 06 Dec, 17:00 IST; target 16:00**
- **Steps:** 0) Run `scripts/check_submission_wordcount.py --final`, and open the repo URL in a private/incognito window to confirm it is publicly visible. 1) CI green. 2) Fill in the SUBMISSION header (name, roll, URL). 3) `git tag submission && git push --tags`. 4) Copy the full SHA from `git rev-parse HEAD` **and** verify it on GitHub web. 5) A commit can't contain its own SHA. So write the SHA of the last *code* commit into SUBMISSION.md, commit that doc change, and give the coordinator the SHA of that *final* commit (both before the cutoff). Move the `submission` tag to that final commit (`git tag -f submission && git push -f --tags`). 6) Send the coordinator: name + roll number, "Problem 1 – High-Precision Bond Pricing Engine", repo URL, SHA.
- **Acceptance:** the coordinator has received all 4 items before 17:00 IST; no pushes to `main` afterwards.
