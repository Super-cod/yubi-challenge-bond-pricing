# syntax=docker/dockerfile:1
# All base images are pinned by digest. The Rust toolchain comes from the official rust
# image (matching rust-toolchain.toml), so the build never downloads rustup, a toolchain,
# or apt packages; that was most of the cold-build time.

FROM ghcr.io/astral-sh/uv:0.6.14@sha256:3362a526af7eca2fcd8604e6a07e873fb6e4286d8837cb753503558ce1213664 AS uv
FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64 AS pybase

FROM rust:1.99.0-slim-bookworm@sha256:2c3a22f0a5533ea2dd5a16627bc841228151faa2d4de2644ac9987e4a2f1f2fa AS builder
# CPython 3.12 from the same pinned image the runtime uses (both are Debian bookworm), so
# the wheel is built against exactly the runtime interpreter and nothing is downloaded.
COPY --from=pybase /usr/local/bin/ /usr/local/bin/
COPY --from=pybase /usr/local/lib/ /usr/local/lib/
COPY --from=pybase /usr/local/include/ /usr/local/include/
COPY --from=uv /uv /uvx /usr/local/bin/
RUN ldconfig && python3.12 --version
ENV PYO3_PYTHON=/usr/local/bin/python3.12 \
    UV_PYTHON=/usr/local/bin/python3.12 UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy

WORKDIR /build
COPY rust-toolchain.toml Cargo.toml Cargo.lock ./
COPY src/bondpx_core/Cargo.toml src/bondpx_core/
# Pre-fetch crates in a cached layer (the image already has the pinned toolchain).
RUN mkdir -p src/bondpx_core/src && echo "pub fn _stub() {}" > src/bondpx_core/src/lib.rs \
    && rustc --version && cargo fetch --locked

COPY pyproject.toml uv.lock README.md ./
RUN uv export --frozen --no-dev --no-emit-project -o /reqs.txt

COPY src/ src/
RUN uvx --from maturin==1.8.3 maturin build --release --locked --compatibility off \
    -i /usr/local/bin/python3.12 -o /wheels

FROM builder AS test
# Shared libraries for CPython stdlib modules used by the test tooling (sqlite3, readline, ...)
# that the rust base image lacks. Not needed by the release build or the runtime image.
RUN apt-get update && apt-get install -y --no-install-recommends \
    libsqlite3-0 libreadline8 libncursesw6 libgdbm6 \
    && rm -rf /var/lib/apt/lists/*
RUN uv sync --frozen
ENV BONDPX_REQUIRE_RUST=1 HYPOTHESIS_PROFILE=ci
COPY tests/ tests/
COPY scripts/ scripts/
COPY data/ data/
CMD ["sh", "-c", "cargo test --release --locked && uv run pytest -q"]

FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64 AS runtime
RUN useradd -m -u 10001 app
WORKDIR /app
RUN mkdir -p /app/out && chown app:app /app/out

# uv is used only to install the hash-pinned lock export, then removed.
COPY --from=uv /uv /usr/local/bin/uv
COPY --from=builder /reqs.txt /reqs.txt
COPY --from=builder /wheels/*.whl /wheels/
RUN uv pip install --system --no-cache --require-hashes -r /reqs.txt \
    && uv pip install --system --no-cache --no-deps /wheels/*.whl \
    && rm -rf /wheels /reqs.txt /usr/local/bin/uv

COPY data/sample data/sample
USER app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
ENTRYPOINT []
CMD ["bondpx", "run", "--data", "data/sample", "--out", "out"]
