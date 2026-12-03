"""Pytest configuration, Hypothesis profiles, and shared fixtures (T-108)."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from hypothesis import settings

settings.register_profile("dev", max_examples=500, deadline=None)
settings.register_profile("ci", max_examples=200, derandomize=True, deadline=None)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "dev"))


@pytest.fixture(scope="session")
def sample_dir() -> Path:
    """Path to the committed synthetic sample data directory."""
    return Path(__file__).resolve().parent.parent / "data" / "sample"


@pytest.fixture(scope="session")
def rust_core() -> object:
    """Return `bondpx._core`, skipping unless `BONDPX_REQUIRE_RUST=1`."""
    try:
        from bondpx import _core

        return _core
    except ImportError as exc:
        if os.environ.get("BONDPX_REQUIRE_RUST", "").strip().lower() in {"1", "true", "yes"}:
            pytest.fail(f"BONDPX_REQUIRE_RUST=1 is set but bondpx._core failed to import: {exc}")
        pytest.skip(f"bondpx._core extension not built: {exc}")
