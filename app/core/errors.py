from __future__ import annotations

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.exceptions import ProxyError


def openai_error_payload(
    message: str,
    *,
    error_type: str,
    code: str | None = None,
    param: str | None = None,
) -> dict:
    return {"error": {"message": message, "type": error_type, "code": code, "param": param}}


async def proxy_error_handler(_: Request, exc: ProxyError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content=openai_error_payload(exc.message, error_type=exc.error_type, code=exc.code, param=exc.param),
    )


async def http_exception_handler(_: Request, exc: StarletteHTTPException) -> JSONResponse:
    message = exc.detail if isinstance(exc.detail, str) else "Request failed"
    return JSONResponse(
        status_code=exc.status_code,
        content=openai_error_payload(message, error_type="invalid_request_error", code="http_error"),
    )


async def validation_exception_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(
        status_code=400,
        content=openai_error_payload(
            "Invalid request",
            error_type="invalid_request_error",
            code="validation_error",
            param="body",
        ),
    )


async def unhandled_exception_handler(_: Request, __: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=500,
        content=openai_error_payload("Internal server error", error_type="server_error", code="internal_error"),
    )
