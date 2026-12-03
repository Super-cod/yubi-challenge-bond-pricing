"""Smoke tests for package and native extension imports (T-101, T-102, T-108)."""

import bondpx


def test_package_version() -> None:
    assert bondpx.__version__ == "0.1.0"


def test_core_version(rust_core: object) -> None:
    assert rust_core.version() == "0.1.0"  # type: ignore[attr-defined]
