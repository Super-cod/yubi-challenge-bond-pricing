"""RFC 7807 `application/problem+json` error handlers (T-509)."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import ORJSONResponse

from bondpx.errors import BondPxError, RequestTimeoutError


def problem_response(
    *,
    status: int,
    title: str,
    detail: str,
    code: str,
    errors: list[dict[str, Any]] | None = None,
) -> ORJSONResponse:
    body: dict[str, Any] = {
        "type": f"https://bondpx.dev/errors/{code}",
        "title": title,
        "status": status,
        "detail": detail,
        "code": code,
    }
    if errors is not None:
        body["errors"] = errors
    return ORJSONResponse(
        status_code=status,
        content=body,
        media_type="application/problem+json",
    )


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(RequestTimeoutError)
    async def _timeout_handler(_req: Request, exc: RequestTimeoutError) -> ORJSONResponse:
        return problem_response(
            status=503,
            title="Compute Timeout",
            detail=exc.message,
            code=exc.code,
        )

    @app.exception_handler(BondPxError)
    async def _bondpx_handler(_req: Request, exc: BondPxError) -> ORJSONResponse:
        return problem_response(
            status=422,
            title=exc.__class__.__name__,
            detail=exc.message,
            code=exc.code,
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_handler(_req: Request, exc: RequestValidationError) -> ORJSONResponse:
        errs = [
            {"loc": list(e.get("loc", ())), "msg": str(e.get("msg", ""))}
            for e in exc.errors()
        ]
        return problem_response(
            status=422,
            title="Validation Error",
            detail="Request validation failed",
            code="E_VALIDATION",
            errors=errs,
        )

    @app.exception_handler(Exception)
    async def _unhandled_handler(_req: Request, _exc: Exception) -> ORJSONResponse:
        return problem_response(
            status=500,
            title="Internal Server Error",
            detail="An unexpected internal error occurred",
            code="E_INTERNAL",
        )
