# DEVELOPMENT_WORKFLOW.md — Skills & Engineering Workflow for `bondpx`

This document maps the installed Antigravity skills (documented in [SKILLS_SETUP_REPORT.md](../SKILLS_SETUP_REPORT.md)) to every phase and task in [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md).

> **Core Principle:** Activate only the skills relevant to the active task. UI/frontend skills (`ui-ux-pro-max`, `frontend-design`, `playwright-skill`, `awesome-design-md`) remain **dormant** throughout this project because `bondpx` is a backend/CLI/REST library with no frontend UI.

---

## 1. Skill-to-Phase & Task Mapping

| Phase | Tasks | Primary Skills to Activate | Purpose in This Phase |
|---|---|---|---|
| **Phase 0: Admin & Process** | `T-000`–`T-003` | `ponytail`, `using-superpowers`, `verification-before-completion` | Keep environment setup, `.gitignore`/`.gitattributes`, and `AI_AUDIT_LOG.md` minimal and verified before moving to Phase 1. |
| **Phase 1: Foundation** | `T-101`–`T-108` | `uv-package-manager`, `modern-python`, `deployment-pipeline-design`, `python-testing-patterns`, `ponytail`, `test-driven-development` | Pin `pyproject.toml`/`uv.lock` (`T-101`), configure `bondpx_core` + `maturin` (`T-102`), validate the <150s multi-stage Docker cold-build spike (`T-103`), and set up `pytest` + `hypothesis` profiles (`T-108`). |
| **Phase 2: Data Models & Contracts** | `T-201`–`T-207` | `modern-python`, `python-type-safety`, `python-testing-patterns`, `property-based-testing`, `ponytail`, `test-driven-development` | Enforce strict Pydantic v2 domain models (`T-203`), date serial round-trips (`T-204`), BOM/CRLF-safe CSV/JSON loaders (`T-205`), deterministic writers (`T-206`), and seeded out-of-sample data generation (`T-207`). |
| **Phase 3: Python Reference Core** | `T-301`–`T-317` | `test-driven-development`, `python-testing-patterns`, `property-based-testing`, `python-type-safety`, `python-performance-optimization`, `ponytail`, `systematic-debugging` | Implement pure, deterministic financial reference functions (calendars, BDC, day-count fractions, schedules, cash flows, pricing, solvers, risk, elasticity) using red/green TDD and Hypothesis invariants. |
| **Phase 4: Rust Core (`bondpx_core`)** | `T-401`–`T-413` | `domain-fintech`, `m04-zero-cost`, `m10-performance`, `unsafe-checker`, `rust-review`, `test-driven-development`, `ponytail` | Port Layers 1–7 line-for-line into Rust with zero-cost abstractions, deterministic `f64` operation order, `rayon` batch parallelism (`T-411`), safe PyO3/`PyBuffer` FFI (`T-412`), and strict `unsafe` auditing. |
| **Phase 5: Engine & Interfaces** | `T-501`–`T-509` | `fastapi-templates`, `python-type-safety`, `python-performance-optimization`, `sharp-edges`, `ponytail`, `requesting-code-review` | Build columnar marshalling (`T-501`), capability-routing façade (`T-503`), CLI (`T-504`–`T-505`), FastAPI app/routes (`T-506`–`T-508`), and RFC 7807 error handlers (`T-509`) without footgun defaults. |
| **Phase 6: Security Hardening** | `T-601`–`T-604` | `audit-context-building`, `differential-review`, `sharp-edges`, `supply-chain-risk-auditor`, `semgrep`, `codeql`, `sarif-parsing` | Audit input size/batch limits (`T-601`), non-root container hardening (`T-602`), `uv.lock`/`Cargo.lock` dependency & supply-chain risk (`T-603`–`T-604`), and static analysis scans. |
| **Phase 7: Testing (Cross-Cutting)** | `T-701`–`T-711` | `python-testing-patterns`, `property-based-testing`, `rust-review`, `systematic-debugging`, `verification-before-completion` | Build golden ISDA/QuantLib fixtures (`T-701`), Hypothesis & `proptest` invariants (`T-702`, `T-709`), adversarial inputs (`T-703`), Python↔Rust parity (`T-704`), determinism (`T-705`), API/concurrency/E2E tests (`T-706`, `T-708`, `T-710`). |
| **Phase 8: Performance** | `T-801`–`T-803` | `python-performance-optimization`, `m10-performance`, `ponytail`, `verification-before-completion` | Run throughput/latency benchmarks (`T-801`), profile & optimize hot paths (`T-802`), and evaluate schedule caching (`T-803`) only if needed and without breaking determinism. |
| **Phase 9: Deployment & CI** | `T-901`–`T-904` | `deployment-pipeline-design`, `github-actions-templates`, `verification-before-completion` | Finalize multi-stage `Dockerfile` (`T-901`), re-verify <150s cold build (`T-903`), and configure GitHub Actions CI (`T-904`). |
| **Phase 10: Docs & Submission** | `T-1001`–`T-1006` | `ponytail`, `verification-before-completion`, `finishing-a-development-branch` | Write concise `README.md` (`T-1001`) and ≤800-word `SUBMISSION.md` (`T-1002`–`T-1003`), finalize `AI_AUDIT_LOG.md` (`T-1004`), and freeze/tag submission SHA (`T-1006`). |

---

## 2. When Each Skill Should Be Activated

### Always-Relevant Workflow Guardrails
- **`using-superpowers` / `executing-plans`**: At the start of each task from [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md), follow the exact spec in `SYSTEM_ARCHITECTURE.md`, `DATABASE_DESIGN.md`, and `API_SPECIFICATION.md` without redesigning mid-task.
- **`ponytail`**: Active during all coding tasks to keep diffs minimal, avoid speculative abstractions/wrappers, and adhere to MoSCoW cut lines (`Must` before `Should`; skip `Could`).
- **`verification-before-completion`**: Activated before marking **any** task done—never claim a task passes without running its acceptance commands after the final edit.

### Task-Triggered Specializations
- **`test-driven-development`**: Activate before writing any production code in Phases 1–5. Write the failing unit/golden/property test first, observe it fail, then implement.
- **`systematic-debugging`**: Activate whenever a test fails, Python↔Rust parity drifts, or a Docker/PyO3 build breaks—diagnose root cause before editing, and log genuine AI mistakes in `docs/AI_AUDIT_LOG.md` (`T-003`).
- **`python-testing-patterns` & `property-based-testing`**: Activate for all financial math (`T-301`–`T-317`) and `T-701`–`T-705` to test edge cases (leap years, Feb 29, EOM, stubs, `NaN`/`±inf`/`-0.0`, monotonicity, put/call/yield bounds) across whole input domains via Hypothesis.
- **`domain-fintech`, `m04-zero-cost`, `m10-performance`, `unsafe-checker`, `rust-review`**: Activate only when working in `src/bondpx_core` (Phase 1 `T-102`, Phase 4 `T-401`–`T-413`, Phase 7 `T-709`, Phase 8 `T-802`).
- **`fastapi-templates`**: Activate only for `T-506`–`T-509` (FastAPI app, schemas, routes, RFC 7807 error handlers).
- **`uv-package-manager` & `modern-python`**: Activate for dependency pinning (`T-101`, `T-603`), `ruff`/`mypy` config (`T-107`), and `uv export` in Docker (`T-103`, `T-901`).
- **`deployment-pipeline-design` & `github-actions-templates`**: Activate for Dockerfile/cold-build tasks (`T-103`, `T-901`, `T-903`) and CI workflow (`T-904`).
- **Dormant Skills (Do Not Activate):** `ui-ux-pro-max`, `frontend-design`, `playwright-skill`, `awesome-design-md` (no frontend/browser UI in scope).

---

## 3. Development & Testing Workflow

1. **Select One Task:** Work on one task ID at a time from [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md) (respecting dependencies and `M` → `S` priority).
2. **Red-Green TDD (`test-driven-development` + `ponytail`):**
   - Read the exact contract in `SYSTEM_ARCHITECTURE.md` / `DATABASE_DESIGN.md` / `API_SPECIFICATION.md`.
   - Write the minimal failing test (`pytest` / `hypothesis` / `cargo test`) covering the task's acceptance criteria and edge cases.
   - Implement the smallest clean solution that passes the test.
3. **Python Reference First, Rust Parity Second:**
   - Phase 3 (`python` backend) is the source of truth.
   - Phase 4 (`rust` backend) mirrors Layers 1–7 with identical operation order and is verified against Python via `tests/parity/` (`T-704`) with `BONDPX_REQUIRE_RUST=1`.
4. **Debug & Log (`systematic-debugging` + `T-003`):**
   - On any unexpected failure, inspect the failing input/diff first. Record genuine AI-generated bugs caught by tests or reviews in `docs/AI_AUDIT_LOG.md`.

---

## 4. Code Review Requirements

- **Pre-Merge / Phase Gate Review (`requesting-code-review`, `differential-review`):**
  - Review changes against `SYSTEM_ARCHITECTURE.md` invariants: no wall-clock/randomness/unordered parallel reductions in pricing outputs; `-0.0` normalized to `0.0`; `NaN`/`±inf` rejected at boundaries.
- **API & Config Ergonomics (`sharp-edges`):**
  - Verify fail-closed defaults: unknown CSV/JSON columns rejected, duplicate `bond_id` rejected, invalid env vars raise `ValueError` at startup, and optional `BONDPX_API_KEY` uses constant-time comparison.
- **Rust & FFI Review (`rust-review`, `unsafe-checker`):**
  - Every `unsafe` block (e.g., `PyBuffer` / FFI boundaries in `T-412`) requires an explicit `// SAFETY:` comment and `T-709` FFI robustness tests.
  - Verify `extension-module` is enabled only in `pyproject.toml` `[tool.maturin]`, never as a default feature in `Cargo.toml`.

---

## 5. Security Verification Requirements

Executed continuously and consolidated in **Phase 6 (`T-601`–`T-604`)**:
1. **Input & Resource Limits (`T-601`, `sharp-edges`):** Verify `BONDPX_MAX_INPUT_MB`, `BONDPX_MAX_BATCH`, `BONDPX_MAX_BODY_MB`, `BONDPX_REQUEST_TIMEOUT_S`, and CSV formula-injection neutralization (`= + - @` prefixing in `T-206`).
2. **Container Hardening (`T-602`):** Non-root user (`app`, UID 10001), base images pinned by `@sha256:` digest, `.dockerignore` excluding `.git`, `.env*`, and `docs/`.
3. **Supply-Chain & Dependency Audit (`T-603`, `T-604`, `supply-chain-risk-auditor`):**
   - Pin all dependencies via `uv.lock`, `Cargo.lock`, and `rust-toolchain.toml`.
   - Run `pip-audit` (and `cargo audit` if available) and `gitleaks` pre-commit secret scanning.
4. **Static Analysis (`semgrep` / `codeql` / `sarif-parsing`):** Run targeted static analysis on `src/bondpx` and `src/bondpx_core` before final freeze (`T-1006`) if scanners are available locally or in CI.

---

## 6. Task Completion Criteria

Every task in [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md) is **Done** only when all of the following pass after the final edit (`verification-before-completion`):

1. **Task Acceptance Criteria:** All outputs and assertions listed in the task's `Acceptance` and `Tests` bullets pass.
2. **Quality Gates:**
   - Python: `uv run ruff check .` and `uv run mypy src/bondpx` pass (once `T-107` is in place), and `uv run pytest` passes with no unapproved skips.
   - Rust (Phase 4+): `cargo test --locked`, `cargo clippy -- -D warnings`, and `BONDPX_REQUIRE_RUST=1 uv run pytest -m parity` pass.
3. **Scope & Determinism Check:** No unrequested features (`ponytail`), no silent fallbacks, and byte-identical outputs on repeated runs.
4. **Documentation Sync:** Any measured timings (`T-103`, `T-903`) or AI-detected bug fixes (`T-003`) are recorded in `docs/DEPLOYMENT_PLAN.md` §6 and `docs/AI_AUDIT_LOG.md`.
