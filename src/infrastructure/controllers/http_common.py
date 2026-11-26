"""Response envelope, error mapping and bearer authentication shared by controllers."""
import logging
from typing import Any, Callable

from fastapi.responses import JSONResponse

from src.application.errors import (
    AttendanceAlreadyRecordedError,
    AuthenticationError,
    CapacitationAlreadyAssignedError,
    CapacitationNotFoundError,
    ConflictError,
    EmailAlreadyRegisteredError,
    EmployeeNotFoundError,
    ForbiddenError,
    IncidentTypeNotFoundError,
    IntegrityRuleError,
    InvalidCommandError,
    NotFoundError,
    TooManyAttemptsError,
)
from src.domain.errors import AccessDeniedError, DomainError, InvalidTokenError
from src.domain.models.session import Session
from src.domain.ports.token_issuer import TokenIssuer

logger = logging.getLogger(__name__)

# Most specific classes first. DomainError is the catch-all for broken invariants.
_ERROR_MAP: tuple[tuple[type[Exception], int, str], ...] = (
    (InvalidCommandError, 400, "INVALID_REQUEST"),
    (InvalidTokenError, 401, "UNAUTHENTICATED"),
    (AuthenticationError, 401, "UNAUTHENTICATED"),
    (ForbiddenError, 403, "FORBIDDEN"),
    (AccessDeniedError, 403, "FORBIDDEN"),
    (TooManyAttemptsError, 429, "TOO_MANY_ATTEMPTS"),
    (IntegrityRuleError, 400, "INVALID_REQUEST"),
    (NotFoundError, 404, "NOT_FOUND"),
    (ConflictError, 409, "CONFLICT"),
    (EmployeeNotFoundError, 404, "NOT_FOUND"),
    (CapacitationNotFoundError, 404, "NOT_FOUND"),
    (IncidentTypeNotFoundError, 404, "NOT_FOUND"),
    (AttendanceAlreadyRecordedError, 409, "CONFLICT"),
    (EmailAlreadyRegisteredError, 409, "CONFLICT"),
    (CapacitationAlreadyAssignedError, 409, "CONFLICT"),
    (DomainError, 400, "INVALID_REQUEST"),
)


def success(message: str, data: dict[str, Any] | None = None, status: int = 200) -> JSONResponse:
    body: dict[str, Any] = {"success": True, "message": message}
    if data is not None:
        body["data"] = data
    return JSONResponse(body, status_code=status)


def failure(message: str, code: str, status: int) -> JSONResponse:
    body = {"success": False, "message": message, "error": {"code": code}}
    return JSONResponse(body, status_code=status)


def respond(action: Callable[[], JSONResponse]) -> JSONResponse:
    """Run `action` and translate application and domain errors into HTTP responses."""
    try:
        return action()
    except Exception as exc:
        for error_type, status, code in _ERROR_MAP:
            if isinstance(exc, error_type):
                return failure(str(exc), code, status)
        logger.exception("Unhandled error")
        return failure("internal server error", "INTERNAL_ERROR", 500)


def authenticate(tokens: TokenIssuer, authorization: str | None) -> Session:
    """Build the caller's Session from an `Authorization: Bearer <jwt>` header.

    Raises InvalidTokenError when the header is missing, malformed, or the token is invalid.
    """
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise InvalidTokenError("missing or malformed Authorization header")
    return tokens.verify(token.strip())
