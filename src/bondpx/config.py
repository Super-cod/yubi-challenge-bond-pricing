"""Environment-driven runtime configuration (T-106)."""

from __future__ import annotations

import os
from dataclasses import dataclass

_VALID_BACKENDS = frozenset({"auto", "rust", "python"})
_VALID_LOG_LEVELS = frozenset({"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"})


def _parse_positive_int(name: str, raw: str | None, default: int) -> int:
    if raw is None or raw == "":
        return default
    try:
        val = int(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer, got {raw!r}") from exc
    if val <= 0:
        raise ValueError(f"{name} must be > 0, got {val}")
    return val


@dataclass(frozen=True, slots=True)
class AppConfig:
    """Validated runtime configuration loaded from environment variables."""

    log_level: str
    backend: str
    threads: int
    max_batch: int
    max_body_mb: int
    request_timeout_s: int
    max_input_mb: int
    api_key: str | None
    require_rust: bool


def load_config() -> AppConfig:
    """Read and validate `BONDPX_*` environment variables."""
    log_level = os.environ.get("BONDPX_LOG_LEVEL", "INFO").upper()
    if log_level not in _VALID_LOG_LEVELS:
        raise ValueError(
            f"BONDPX_LOG_LEVEL must be one of {sorted(_VALID_LOG_LEVELS)}, got {log_level!r}"
        )

    backend = os.environ.get("BONDPX_BACKEND", "auto").lower()
    if backend not in _VALID_BACKENDS:
        raise ValueError(
            f"BONDPX_BACKEND must be one of {sorted(_VALID_BACKENDS)}, got {backend!r}"
        )

    default_threads = os.cpu_count() or 1
    threads = _parse_positive_int(
        "BONDPX_THREADS", os.environ.get("BONDPX_THREADS"), default_threads
    )
    max_batch = _parse_positive_int(
        "BONDPX_MAX_BATCH", os.environ.get("BONDPX_MAX_BATCH"), 100_000
    )
    max_body_mb = _parse_positive_int(
        "BONDPX_MAX_BODY_MB", os.environ.get("BONDPX_MAX_BODY_MB"), 50
    )
    request_timeout_s = _parse_positive_int(
        "BONDPX_REQUEST_TIMEOUT_S", os.environ.get("BONDPX_REQUEST_TIMEOUT_S"), 30
    )
    max_input_mb = _parse_positive_int(
        "BONDPX_MAX_INPUT_MB", os.environ.get("BONDPX_MAX_INPUT_MB"), 2048
    )

    api_key_raw = os.environ.get("BONDPX_API_KEY")
    api_key = api_key_raw if api_key_raw else None

    require_rust_raw = os.environ.get("BONDPX_REQUIRE_RUST", "")
    require_rust = require_rust_raw.strip().lower() in {"1", "true", "yes"}

    return AppConfig(
        log_level=log_level,
        backend=backend,
        threads=threads,
        max_batch=max_batch,
        max_body_mb=max_body_mb,
        request_timeout_s=request_timeout_s,
        max_input_mb=max_input_mb,
        api_key=api_key,
        require_rust=require_rust,
    )
