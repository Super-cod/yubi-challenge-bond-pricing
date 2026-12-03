"""Determinism tests verifying byte-identical SHA-256 outputs across runs (T-705)."""

from pathlib import Path

import pytest

from bondpx.engine.facade import run_pipeline


@pytest.mark.parametrize("backend", ["python", "rust"])
def test_pipeline_byte_identical_across_runs(
    sample_dir: Path, tmp_path: Path, backend: str, rust_core: object
) -> None:
    _ = rust_core
    r1 = run_pipeline(sample_dir, tmp_path / "out1", backend=backend)
    r2 = run_pipeline(sample_dir, tmp_path / "out2", backend=backend)
    assert r1.output_sha256 == r2.output_sha256
    assert r1.n_bonds == 2000
    assert r1.n_ok == 2000
    assert r1.n_error == 0
