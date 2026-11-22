"""Envelope-shaped responses for errors raised by the framework itself."""
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

from src.infrastructure.controllers.http_common import failure

_CODES = {404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED"}


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, __: RequestValidationError):
        return failure("request body must be a JSON object", "INVALID_REQUEST", 400)

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException):
        code = _CODES.get(exc.status_code, "HTTP_ERROR")
        return failure(str(exc.detail), code, exc.status_code)
