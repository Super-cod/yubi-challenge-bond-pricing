"""Unit tests for logging and environment configuration (T-106)."""

import json
import logging

import pytest

from bondpx.config import load_config
from bondpx.logging_config import configure_logging


def test_load_config_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    for var in (
        "BONDPX_LOG_LEVEL",
        "BONDPX_BACKEND",
        "BONDPX_THREADS",
        "BONDPX_MAX_BATCH",
        "BONDPX_MAX_BODY_MB",
        "BONDPX_REQUEST_TIMEOUT_S",
        "BONDPX_MAX_INPUT_MB",
        "BONDPX_API_KEY",
        "BONDPX_REQUIRE_RUST",
    ):
        monkeypatch.delenv(var, raising=False)

    cfg = load_config()
    assert cfg.log_level == "INFO"
    assert cfg.backend == "auto"
    assert cfg.max_batch == 100_000
    assert cfg.max_body_mb == 50
    assert cfg.api_key is None
    assert cfg.require_rust is False


@pytest.mark.parametrize(
    ("env_var", "value"),
    [
        ("BONDPX_LOG_LEVEL", "TRACE"),
        ("BONDPX_BACKEND", "cuda"),
        ("BONDPX_MAX_BATCH", "0"),
        ("BONDPX_MAX_BATCH", "abc"),
        ("BONDPX_THREADS", "-1"),
    ],
)
def test_load_config_invalid_values(
    monkeypatch: pytest.MonkeyPatch, env_var: str, value: str
) -> None:
    monkeypatch.setenv(env_var, value)
    with pytest.raises(ValueError):
        load_config()


def test_configure_logging_idempotent_json(capsys: pytest.CaptureFixture[str]) -> None:
    logger = configure_logging("INFO")
    configure_logging("INFO")
    assert len(logger.handlers) == 1
    logger.info("hello", extra={"run_id": "r1"})
    captured = capsys.readouterr()
    data = json.loads(captured.err.strip())
    assert data["level"] == "INFO"
    assert data["message"] == "hello"
    assert data["run_id"] == "r1"
    logging.getLogger("bondpx").handlers.clear()
