"""End-to-end CLI pipeline test (T-708)."""

import json
from pathlib import Path

from typer.testing import CliRunner

from bondpx.cli import app


def test_cli_gen_data_and_run_e2e(tmp_path: Path) -> None:
    runner = CliRunner()
    data_dir = tmp_path / "data"
    out_dir = tmp_path / "out"

    r_gen = runner.invoke(app, ["gen-data", "--seed", "7", "--count", "20", "--out", str(data_dir)])
    assert r_gen.exit_code == 0

    r_run = runner.invoke(
        app, ["run", "--data", str(data_dir), "--out", str(out_dir), "--backend", "auto"]
    )
    assert r_run.exit_code == 0
    report = json.loads(r_run.stdout)
    assert report["n_bonds"] == 20
    assert report["n_ok"] == 20
    assert (out_dir / "results.csv").exists()
    assert (out_dir / "cashflows.csv").exists()
    assert (out_dir / "elasticity.json").exists()
    assert (out_dir / "run_report.json").exists()


def test_cli_reports_bad_input_as_one_line_error(tmp_path: Path) -> None:
    from typer.testing import CliRunner

    from bondpx.cli import app

    result = CliRunner().invoke(app, ["run", "--data", str(tmp_path), "--out", str(tmp_path / "o")])
    assert result.exit_code == 2
    assert "error [E_VALIDATION]" in result.output
    assert "Traceback" not in result.output
