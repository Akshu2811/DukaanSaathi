"""Every API error is {"error": {"code", "message", "details"}} with a stable code.

The frontend (and, from Phase 2, the assistant's templates) maps codes to localized text.

Besides `DomainError` (business rules), one handler each covers:
- invalid input (422 VALIDATION_ERROR): `details.errors` lists {loc, type, msg} per problem. The
  submitted value is never repeated: FastAPI's default handler returns it as `input`, which would
  send a password back, and crashes (500) on values JSON cannot carry (NaN, broken Unicode).
- routing errors (404 ROUTE_NOT_FOUND, 405 METHOD_NOT_ALLOWED) and unreadable bodies (400).
- unexpected exceptions (500 INTERNAL_ERROR): still a 500, with no internals in the reply. Starlette
  raises the exception again after replying, so the server log keeps the full traceback.
"""

import re
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException


class DomainError(Exception):
    status_code = 422
    # Extra response headers (for example Retry-After on 503 LOGIN_BUSY).
    headers: dict[str, str] | None = None

    def __init__(
        self,
        code: str,
        message: str,
        *,
        details: dict[str, Any] | None = None,
        status_code: int | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or {}
        if status_code is not None:
            self.status_code = status_code


class NotFoundError(DomainError):
    status_code = 404


class ConflictError(DomainError):
    status_code = 409


class ErrorBody(BaseModel):
    code: str = Field(description="Stable code, for example VALIDATION_ERROR or CUSTOMER_NOT_FOUND.")
    message: str = Field(description="Plain English text for developers; the UI maps the code instead.")
    details: dict[str, Any] = Field(
        description="Depends on the code. For VALIDATION_ERROR: `errors`, a list of {loc, type, msg}."
    )


class ErrorOut(BaseModel):
    """The body of every error reply (documentation only)."""

    error: ErrorBody


# FastAPI(responses=…): replaces the {"detail": …} shape in the generated API docs.
ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    422: {"model": ErrorOut, "description": "Invalid input (VALIDATION_ERROR) or a business rule refused it"}
}

_HTTP_CODES = {400: "BAD_REQUEST", 404: "ROUTE_NOT_FOUND", 405: "METHOD_NOT_ALLOWED"}
_FIELD_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,39}")
_HIDDEN = "(unknown field)"


def _error_response(
    status_code: int, code: str, message: str, details: dict[str, Any], headers: Any = None
) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": code, "message": message, "details": details}},
        headers=headers,
    )


async def _handle_domain_error(_request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, DomainError)
    return _error_response(exc.status_code, exc.code, exc.message, exc.details, exc.headers)


def _problem(error: dict[str, Any], *, sensitive: bool) -> dict[str, Any]:
    """Where and why, never what was sent. Only `loc`, `type` and `msg` are copied; `input` and
    `ctx` are not. An unknown field's name also comes from the caller, so it is shown only when it
    looks like a field name, and never for a sign-in request."""
    loc = list(error["loc"])
    if error["type"] == "extra_forbidden" and loc:
        if sensitive or not _FIELD_NAME.fullmatch(str(loc[-1])):
            loc[-1] = _HIDDEN
    return {"loc": loc, "type": error["type"], "msg": error["msg"]}


async def _handle_validation_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    sensitive = request.url.path.startswith("/api/auth/")
    problems = [_problem(e, sensitive=sensitive) for e in exc.errors()]
    return _error_response(422, "VALIDATION_ERROR", "Some details are not valid.", {"errors": problems})


async def _handle_http_error(_request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)
    code = _HTTP_CODES.get(exc.status_code, "HTTP_ERROR")
    return _error_response(exc.status_code, code, str(exc.detail), {}, exc.headers)


async def _handle_unexpected_error(_request: Request, _exc: Exception) -> JSONResponse:
    return _error_response(500, "INTERNAL_ERROR", "Something went wrong on the server.", {})


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(DomainError, _handle_domain_error)
    app.add_exception_handler(RequestValidationError, _handle_validation_error)
    app.add_exception_handler(StarletteHTTPException, _handle_http_error)
    app.add_exception_handler(Exception, _handle_unexpected_error)
