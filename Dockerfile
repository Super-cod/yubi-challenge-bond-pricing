FROM python:3.12-slim-bookworm AS builder

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl gcc libc6-dev ca-certificates \
    && rm -rf /var/lib/apt/lists/*

ENV RUSTUP_HOME=/usr/local/rustup \
    CARGO_HOME=/usr/local/cargo \
    PATH=/usr/local/cargo/bin:$PATH \
    PYO3_PYTHON=/usr/local/bin/python3.12

RUN curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y --profile minimal --default-toolchain none

WORKDIR /build
COPY rust-toolchain.toml Cargo.toml Cargo.lock ./
COPY src/bondpx_core/Cargo.toml src/bondpx_core/
RUN mkdir -p src/bondpx_core/src && echo "pub fn _stub() {}" > src/bondpx_core/src/lib.rs \
    && rustup show active-toolchain || rustup toolchain install \
    && cargo fetch --locked

COPY --from=ghcr.io/astral-sh/uv:0.6.14 /uv /uvx /usr/local/bin/
COPY pyproject.toml uv.lock README.md ./
RUN uv export --frozen --no-dev --no-emit-project -o /reqs.txt

COPY src/ src/
RUN uvx --from maturin==1.8.3 maturin build --release --locked --compatibility off -o /wheels

FROM builder AS test
RUN uv sync --frozen
ENV BONDPX_REQUIRE_RUST=1 HYPOTHESIS_PROFILE=ci
COPY tests/ tests/
COPY scripts/ scripts/
COPY data/ data/
CMD ["sh", "-c", "cargo test --release --locked && uv run pytest -q"]

FROM python:3.12-slim-bookworm AS runtime
RUN useradd -m -u 10001 app
WORKDIR /app
RUN mkdir -p /app/out && chown app:app /app/out

COPY --from=builder /reqs.txt /reqs.txt
COPY --from=builder /wheels/*.whl /wheels/
RUN pip install --no-cache-dir --require-hashes -r /reqs.txt \
    && pip install --no-cache-dir --no-deps /wheels/*.whl \
    && rm -rf /wheels /reqs.txt

COPY data/sample data/sample
USER app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
ENTRYPOINT []
CMD ["bondpx", "run", "--data", "data/sample", "--out", "out"]
