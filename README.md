# `bondpx` — Deterministic High-Precision Bond Pricing Engine

`bondpx` is a deterministic, high-throughput fixed-income pricing engine built with **Python 3.12** (reference core, FastAPI REST API, Typer CLI) and **Rust** (`bondpx_core` via PyO3 + Rayon).

## One-Command Execution (`make run`)

```bash
make run
```

Or without `make`:

```bash
docker build -t bondpx .
mkdir -p out
docker run --rm --user "$(id -u):$(id -g)" -v "$(pwd)/out:/app/out" bondpx bondpx run --data data/sample --out out
```

## Local Development

```bash
uv sync --frozen
uv run maturin develop --release
BONDPX_REQUIRE_RUST=1 uv run pytest -q
uv run bondpx run --data data/sample --out out
uv run bondpx bench --data data/sample
uv run bondpx serve --host 0.0.0.0 --port 8000
```

## Architecture & Interfaces

- **Python Reference Core (`src/bondpx/`):** Dates, holiday calendars, 5 BDCs, 8 day-count conventions, backward/forward stub schedules, step-ups, amortization, accrued interest (incl. ex-coupon), Newton/Brent yield solver, analytic risk, empirical demand elasticity (OLS + HC1).
- **Curves, spreads, callables (Python core):** par-yield bootstrap / zero / discount-factor curves (`curves/`), Z/G/I spreads (`analytics/spreads.py`), yield-to-call and yield-to-worst (`pricing/callable.py`).
- **Routing:** rows with calls or a curve-referencing quote are priced by the Python core (`W_BACKEND_FALLBACK`); everything else goes to Rust. Each Rust run is self-checked against Python on a 200-bond sample.
- **Rust Acceleration (`src/bondpx_core/`):** Columnar PyO3 FFI (`price_batch`) releasing the GIL and executing independent bonds in parallel via `rayon`, with strict input/CSR validation and `catch_unwind` isolation.
- **REST API (`/v1/*`, `/health`, `/docs`):** FastAPI with RFC 7807 `application/problem+json` errors, streamed body-size limits, optional `X-API-Key`, and `X-Request-ID` sanitization.
