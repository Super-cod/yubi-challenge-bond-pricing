"""Repository hygiene checks (T-711)."""

from pathlib import Path


def test_lockfiles_and_hygiene() -> None:
    root = Path(__file__).resolve().parent.parent.parent
    assert (root / "uv.lock").exists()
    assert (root / "Cargo.lock").exists()
    assert (root / "rust-toolchain.toml").exists()
    assert not (root / ".env").exists()
