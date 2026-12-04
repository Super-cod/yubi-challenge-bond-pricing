"""Typer CLI for bondpx (T-504, T-505)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated, NoReturn

import typer

from bondpx.bench.runner import run_benchmark
from bondpx.engine.facade import ParityError, run_pipeline
from bondpx.errors import BondPxError
from bondpx.io.datagen import generate_dataset

app = typer.Typer(name="bondpx", help="Deterministic, high-precision bond pricing engine.")


def _fail(exc: BondPxError, *, exit_code: int) -> NoReturn:
    """Report a domain error as one line on stderr (no traceback) and exit non-zero.

    Exit codes: 2 = invalid input/configuration, 3 = Rust/Python self-parity failure.
    """
    typer.echo(f"error [{exc.code}]: {exc.message}", err=True)
    raise typer.Exit(code=exit_code)


@app.command("run")
def cmd_run(
    data: Annotated[Path, typer.Option("--data", help="Input data directory.")] = Path(
        "data/sample"
    ),
    out: Annotated[Path, typer.Option("--out", help="Output directory.")] = Path("out"),
    backend: Annotated[str, typer.Option("--backend", help="Backend: auto|python|rust.")] = "auto",
) -> None:
    """Run end-to-end batch pricing pipeline."""
    try:
        report = run_pipeline(data, out, backend=backend)
    except ParityError as exc:
        _fail(exc, exit_code=3)
    except BondPxError as exc:
        _fail(exc, exit_code=2)
    typer.echo(json.dumps(report.model_dump(mode="json"), indent=2, sort_keys=True))


@app.command("gen-data")
def cmd_gen_data(
    seed: Annotated[int, typer.Option("--seed", help="PRNG seed.")] = 42,
    count: Annotated[int, typer.Option("--count", help="Number of bonds to generate.")] = 2000,
    out: Annotated[Path, typer.Option("--out", help="Output directory.")] = Path("data/sample"),
) -> None:
    """Generate deterministic synthetic dataset."""
    generate_dataset(seed=seed, count=count, out_dir=out)
    typer.echo(f"Generated {count} bonds (seed={seed}) in {out}")


@app.command("serve")
def cmd_serve(
    host: str = typer.Option("127.0.0.1", "--host", help="Bind host."),
    port: int = typer.Option(8000, "--port", help="Bind port."),
) -> None:
    """Start FastAPI REST server."""
    import uvicorn

    uvicorn.run("bondpx.api.app:app", host=host, port=port)


@app.command("bench")
def cmd_bench(
    data: Annotated[Path, typer.Option("--data", help="Input data directory.")] = Path(
        "data/sample"
    ),
    repeat: Annotated[int, typer.Option("--repeat", min=2, help="Timed runs per backend.")] = 5,
) -> None:
    """Benchmark Python vs Rust batch pricing throughput (mean, stdev, 95% CI)."""
    try:
        stats = run_benchmark(data, repeat=repeat)
    except BondPxError as exc:
        _fail(exc, exit_code=2)
    typer.echo(json.dumps(stats, indent=2, sort_keys=True))
