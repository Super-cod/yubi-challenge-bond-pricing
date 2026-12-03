.PHONY: run run-nomount test bench serve lint build dev clean

run:
	docker build -t bondpx .
	mkdir -p out
	docker run --rm --user "$$(id -u):$$(id -g)" -v "$(CURDIR)/out:/app/out" bondpx bondpx run --data data/sample --out out

run-nomount:
	docker build -t bondpx .
	docker run --rm bondpx bondpx run --data data/sample --out /app/out

test:
	docker build --target test -t bondpx-test .
	docker run --rm bondpx-test

bench:
	uv run bondpx bench --data data/sample

serve:
	uv run bondpx serve --host 0.0.0.0 --port 8000

lint:
	uv run ruff check .
	uv run mypy src/bondpx
	cargo clippy --manifest-path src/bondpx_core/Cargo.toml -- -D warnings

build:
	docker build -t bondpx .

dev:
	uv sync --frozen
	uv run maturin develop --release

clean:
	rm -rf out .pytest_cache .mypy_cache .ruff_cache target/
