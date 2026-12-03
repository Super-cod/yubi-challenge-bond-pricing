# DEPLOYMENT_PLAN.md (Proposed)

## 1. Deployment targets
1. **Evaluation (primary):** the grader clones the repo at the submitted SHA and runs `make run`, or the equivalent `docker build -t bondpx . && docker run --rm bondpx`. It must finish **cold in < 180 s** (target < 150 s).
2. **Service mode:** `docker run -p 8000:8000 bondpx bondpx serve --host 0.0.0.0 --port 8000` gives a stateless REST API.
3. **Local dev:** `uv sync && uv run maturin develop --release && uv run pytest`.

## 2. Dockerfile design (multi-stage)

```mermaid
flowchart LR
  A[builder: rust slim + python3.12 + maturin + uv] -->|wheel| B[runtime: python:3.12-slim, non-root]
  A -->|wheel + dev deps| C[test: runs pytest + cargo test]
```

Stage `builder` (**revised in review F-04**: the original `rust:*-bookworm` base can't provide Python 3.12, because bookworm's apt ships 3.11):
1. `FROM python:3.12-slim-bookworm@sha256:<digest> AS builder`. Install `gcc` and `libc6-dev` (the linker needed by rustc) and `curl`, plus rustup with `--profile minimal --default-toolchain none`. The toolchain then comes from `rust-toolchain.toml`, so its version is pinned in one place. Copy `uv` (pinned) from `ghcr.io/astral-sh/uv:<version>@sha256:`. *T-103 measures the rustup download time, which counts toward the 3-minute budget.*
2. `COPY Cargo.toml Cargo.lock rust-toolchain.toml ./` and `COPY src/bondpx_core/Cargo.toml src/bondpx_core/`, plus a stub `lib.rs`, then `cargo fetch --locked`. This is the dependency cache layer.
3. `COPY pyproject.toml uv.lock ./` then `uv export --frozen --no-dev --no-emit-project -o /reqs.txt` (with hashes).
4. `COPY src/ src/`, then `uvx --from maturin==<pin> maturin build --release --locked --compatibility off -o /wheels`. The wheel is only used inside this image, so the manylinux audit is skipped.

Stage `runtime` (default, last stage):
1. `FROM python:3.12-slim-bookworm@sha256:<digest>`.
2. Create user `app` with UID 10001. `WORKDIR /app`. `mkdir /app/out && chown app /app/out`.
3. `pip install --no-cache-dir --require-hashes -r /reqs.txt`, then `pip install --no-deps /wheels/*.whl`.
4. `COPY data/sample data/sample`. `USER app`. `ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1`.
5. Host-mounted output: `make run` passes `--user $(id -u):$(id -g)`, so files on the host belong to the caller (review F-06).
6. `ENTRYPOINT []`, `CMD ["bondpx", "run", "--data", "data/sample", "--out", "out"]`.
7. `HEALTHCHECK` applies only in serve mode and is documented (the default CMD is a batch run).

Stage `test`: `FROM builder`, `uv sync --frozen` (with the dev group), installs the wheel, `ENV BONDPX_REQUIRE_RUST=1 HYPOTHESIS_PROFILE=ci PYO3_PYTHON=/usr/local/bin/python3.12`, `CMD ["sh","-c","cargo test --release --locked && pytest -q"]`. `cargo test` works because `extension-module` is enabled only in maturin's build config, never by default in `Cargo.toml` (review F-05).

`.dockerignore`: `.git`, `target/`, `.venv/`, `out/`, `benchmarks/*.json`, `**/__pycache__`, `docs/` (kept out of the image), `.env*`.

## 3. Cold-build time remediation (apply in order if T-103 > 150 s)
1. Drop `lto = "thin"`, keep `codegen-units = 16`.
2. Remove the `numpy` crate and pass raw buffers via the Python buffer protocol (`PyBuffer<f64>`) instead.
3. Use `opt-level = 2`.
4. Pre-build and ship the wheel as a GitHub Release asset referenced by digest. This is a last resort and weakens "builds from source", so document it if used.
5. Fallback: the runtime still works with `BONDPX_BACKEND=python` if the Rust build is skipped (`--build-arg WITH_RUST=0`).

## 4. Environment variables

| Var | Default | Purpose |
|---|---|---|
| `BONDPX_BACKEND` | `auto` | `auto` / `rust` / `python` |
| `BONDPX_THREADS` | CPU count | rayon pool size |
| `BONDPX_LOG_LEVEL` | `INFO` | logging level |
| `BONDPX_MAX_BATCH` | `100000` | API batch limit |
| `BONDPX_MAX_BODY_MB` | `50` | API body limit |
| `BONDPX_API_KEY` | unset | enables API-key auth when set |
| `BONDPX_REQUEST_TIMEOUT_S` | `30` | API compute timeout |
| `BONDPX_MAX_INPUT_MB` | `2048` | CLI input file cap |
| `BONDPX_REQUIRE_RUST` | unset | tests fail (not skip) if the Rust core is missing |

## 5. Production readiness checklist

| Area | Status in submission | Production plan |
|---|---|---|
| Env vars | §4, validated at startup (T-106) | same, injected by the orchestrator |
| Secrets | only `BONDPX_API_KEY`; never in the image or repo | secret manager (Vault/AWS SM) → env var; rotate |
| Database backups | N/A (stateless) | PITR + object versioning if the DATABASE_DESIGN §5 store is adopted |
| Logging | JSON lines on stderr, request id, run id | ship to ELK/Loki; retention policy |
| Monitoring | `run_report.json`, `Server-Timing`, `/health` | Prometheus metrics: request latency histogram, batch throughput, solver non-convergence counter, error-code counters; alerts on error-rate spikes |
| Error tracking | problem+json codes, structured logs | Sentry (or equivalent) for 5xx |
| Security | non-root, pinned digests, input limits, API key, audits | TLS at ingress, network policy, image signing (cosign), SBOM |
| Deployment | Docker image | k8s Deployment, HPA on CPU, readiness = `/health` |
| CI/CD | GitHub Actions: lint, test, e2e-timed, audit (T-904) | + build/push image on tag, deploy on approval |
| Documentation | README, SUBMISSION, docs/* | + runbook (how to add a convention; solver failure triage) |
| Scalability | rayon multi-core in one process | horizontal workers sharded by bond_id; schedule cache; columnar validation fast path (SYSTEM_ARCHITECTURE §11) |

## 6. Developer Environment & Measured Timings

### Verified Host Tool Versions (T-000, Windows 11 + WSL2)

| Tool | Version / Status |
|---|---|
| `rustc` / `cargo` | `1.99.0` (`2026-09-28` / `2026-08-27`) |
| MSVC Build Tools | Visual Studio 2022 Build Tools (`C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools`) |
| `uv` | `0.12.23` (`x86_64-pc-windows-msvc`) |
| Python | `3.12.15` (via `uv python install 3.12`) |
| GNU `make` | `4.4.1` (`ezwinports.make`) |
| `git` | `2.51.0.windows.1` |
| `gh` | Authenticated (`Super-cod`) |
| `docker` / WSL2 | `29.1.3` (WSL2 default distro: `Ubuntu`, v2; `docker run --rm hello-world` verified) |

### Measured Timings (fill in during T-103 and T-903)

| Measurement | Machine | Value |
|---|---|---|
| `docker build` | Windows 11 + Docker Desktop WSL2 | `84.79 s` (warm base layers) |
| `docker run` (sample, 2,000 bonds) | Windows 11 + Docker Desktop WSL2 | `1.52 s` (`price_ms: 210.454 ms`, `rust` backend) |
| Total `docker build` + `docker run` | Windows 11 + Docker Desktop WSL2 | `86.31 s` (< 180 s NM-1 limit) |
| Runtime image size | `docker image inspect bondpx` | `bondpx:latest` (`python:3.12-slim-bookworm`) |

## 7. Release and freeze procedure
See IMPLEMENTATION_PLAN T-1006. Tag `submission`, verify the SHA on GitHub, and make no pushes after Sun 06 Dec 17:00 IST (our own cutoff is 16:00).
