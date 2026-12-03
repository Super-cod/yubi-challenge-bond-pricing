"""Parity test ensuring `codes.rs` matches `enums.py` byte-for-byte (T-202)."""

from pathlib import Path

from scripts.gen_codes import render_codes_rs


def test_codes_rs_in_sync() -> None:
    codes_path = (
        Path(__file__).resolve().parent.parent.parent
        / "src"
        / "bondpx_core"
        / "src"
        / "codes.rs"
    )
    assert codes_path.exists(), "codes.rs not generated; run scripts/gen_codes.py"
    expected = render_codes_rs()
    actual = codes_path.read_text(encoding="utf-8")
    assert actual == expected
