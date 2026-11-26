import json

import pytest

from src.application import errors as app_errors
from src.domain.errors import AccessDeniedError, InvalidScheduleError
from src.infrastructure.controllers.http_common import respond


def _run(exc: Exception):
    def action():
        raise exc

    response = respond(action)
    return response.status_code, json.loads(response.body)["error"]["code"]


@pytest.mark.parametrize(
    "exc, status, code",
    [
        (AccessDeniedError("no"), 403, "FORBIDDEN"),
        (InvalidScheduleError("bad"), 400, "INVALID_REQUEST"),
        (app_errors.TooManyAttemptsError("wait"), 429, "TOO_MANY_ATTEMPTS"),
        (app_errors.IntegrityRuleError("rule"), 400, "INVALID_REQUEST"),
        (app_errors.NotFoundError("x"), 404, "NOT_FOUND"),
        (app_errors.ConflictError("x"), 409, "CONFLICT"),
        (app_errors.EmployeeNotFoundError("x"), 404, "NOT_FOUND"),
        (app_errors.SubsidiaryNotFoundError("x"), 404, "NOT_FOUND"),
        (app_errors.RoomNotFoundError("x"), 404, "NOT_FOUND"),
        (app_errors.AssignmentNotFoundError("x"), 404, "NOT_FOUND"),
        (app_errors.ArcoRequestNotFoundError("x"), 404, "NOT_FOUND"),
        (app_errors.RoleAliasNotFoundError("x"), 404, "NOT_FOUND"),
        (app_errors.EmailAlreadyRegisteredError("x"), 409, "CONFLICT"),
        (app_errors.ClientUuidConflictError("x"), 409, "CONFLICT"),
        (app_errors.AlreadyTerminatedError("x"), 409, "CONFLICT"),
        (app_errors.AssignmentNotPendingError("x"), 409, "CONFLICT"),
        (app_errors.ArcoRequestClosedError("x"), 409, "CONFLICT"),
        (app_errors.RoomNameTakenError("x"), 409, "CONFLICT"),
        (app_errors.NoArrivalError("x"), 409, "CONFLICT"),
    ],
)
def test_error_mapping(exc, status, code):
    assert _run(exc) == (status, code)
