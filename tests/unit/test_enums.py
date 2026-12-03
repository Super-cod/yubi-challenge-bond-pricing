"""Unit tests for enum code tables (T-201)."""

from bondpx.models.enums import (
    ALLOWED_FREQUENCIES,
    ALLOWED_YIELD_FREQUENCIES,
    RUST_EXPORTED_ENUMS,
)


def test_enum_codes_unique_and_contiguous() -> None:
    for enum_cls in RUST_EXPORTED_ENUMS:
        values = [int(m) for m in enum_cls]
        assert len(values) == len(set(values))
        assert values == list(range(len(values)))


def test_allowed_frequencies() -> None:
    assert {0, 1, 2, 4, 12} == ALLOWED_FREQUENCIES
    assert {1, 2, 4, 12} == ALLOWED_YIELD_FREQUENCIES
