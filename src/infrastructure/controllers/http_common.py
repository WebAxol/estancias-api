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
    PermissionNotDeniableError,
    SelfPermissionChangeError,
    TargetRoleNotSupportedError,
    TooManyAttemptsError,
    UnknownPermissionError,
)
from src.domain.errors import AccessDeniedError, DomainError, InvalidTokenError
from src.application.session.authenticate.authenticate_command import (
    AuthenticateCommand,
)
from src.application.session.authenticate.authenticate_usecase import (
    AuthenticateUseCase,
)
from src.domain.models.principal import Principal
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
    (TargetRoleNotSupportedError, 400, "INVALID_REQUEST"),
    (UnknownPermissionError, 400, "INVALID_REQUEST"),
    (PermissionNotDeniableError, 400, "INVALID_REQUEST"),
    (SelfPermissionChangeError, 400, "INVALID_REQUEST"),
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


def map_error(exc: Exception) -> tuple[str, str, int]:
    """Return `(message, code, status)` for an exception. Unknown errors are logged
    and reported as INTERNAL_ERROR without details."""
    for error_type, status, code in _ERROR_MAP:
        if isinstance(exc, error_type):
            return str(exc), code, status
    logger.error("Unhandled error", exc_info=exc)
    return "internal server error", "INTERNAL_ERROR", 500


def respond(action: Callable[[], JSONResponse]) -> JSONResponse:
    """Run `action` and translate application and domain errors into HTTP responses."""
    try:
        return action()
    except Exception as exc:
        return failure(*map_error(exc))


def bearer_token(authorization: str | None) -> str:
    """Extract the token from an `Authorization: Bearer <jwt>` header.

    Raises InvalidTokenError when the header is missing or malformed.
    """
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise InvalidTokenError("missing or malformed Authorization header")
    return token.strip()


def authenticate(use_case: AuthenticateUseCase, authorization: str | None) -> Principal:
    """Parse the Authorization header and confirm it with AuthenticateUseCase."""
    token = bearer_token(authorization)
    return use_case.execute(AuthenticateCommand(access_token=token))


def authenticate_session(tokens: TokenIssuer, authorization: str | None) -> Session:
    """Deprecated: verifies the token only. Controllers move to `authenticate` as
    their use cases take a Principal; remove this when the last one has moved."""
    return tokens.verify(bearer_token(authorization))


def permission_extra(permission: str) -> dict[str, Any]:
    """`openapi_extra` for a route: a permission name, "auth" or "public" (R23.5)."""
    if not permission or not permission.strip():
        raise ValueError("permission must not be empty")
    return {"x-permission": permission}
