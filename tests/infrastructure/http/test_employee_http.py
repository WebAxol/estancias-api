import json

import pytest

from src.application.employee.list.list_usecase import EmployeeListResult
from src.application.errors import (
    AuthenticationError,
    EmployeeNotFoundError,
    PermissionNotDeniableError,
    SelfPermissionChangeError,
    TargetRoleNotSupportedError,
    UnknownPermissionError,
)
from src.domain.errors import AccessDeniedError
from src.domain.models.employee import Employee
from src.domain.models.employee_view import EmployeeView
from src.domain.models.paging import Page, PageResult
from src.domain.models.role_name import RoleName
from src.infrastructure.controllers.employee_http import EmployeeController
from tests.fakes import make_principal


class _Stub:
    """Use case or authenticator stand-in returning a fixed value."""

    def __init__(self, result=None):
        self._result = result

    def execute(self, command):
        return self._result


class _RaisingStub:
    """Use case or authenticator stand-in that raises a fixed exception."""

    def __init__(self, exc: Exception) -> None:
        self._exc = exc

    def execute(self, command):
        raise self._exc


class _ListStub:
    """`ListEmployeesUseCase` stand-in that records the command it received."""

    def __init__(self, result: EmployeeListResult) -> None:
        self._result = result
        self.received_command = None

    def execute(self, command):
        self.received_command = command
        return self._result


def _view(employee_id: int = 1) -> EmployeeView:
    employee = Employee(
        subsidiary_id=1,
        role_id=1,
        name="Ana Lopez",
        email="ana@example.com",
        password_hash="hash",
        id=employee_id,
    )
    return EmployeeView(
        employee=employee,
        role_name=RoleName.EMPLOYEE,
        role_alias=None,
        personnel_type_name="General",
    )


def _result(employee_id: int = 1, permissions=None) -> EmployeeListResult:
    view = _view(employee_id)
    page = PageResult(items=(view,), total=1, page=Page())
    return EmployeeListResult(page=page, permissions=permissions or {})


def _controller(list_stub: _ListStub) -> EmployeeController:
    principal = make_principal()
    return EmployeeController(
        register=_Stub(),
        list_employees=list_stub,
        get_employee=_Stub(),
        update_employee=_Stub(),
        tokens=_Stub(),
        change_password=_Stub(),
        authenticator=_Stub(principal),
        terminate_employee=_Stub(),
        reinstate_employee=_Stub(),
    )


def _override_controller(
    override_stub, authenticator=None
) -> EmployeeController:
    principal = make_principal()
    return EmployeeController(
        register=_Stub(),
        list_employees=_Stub(),
        get_employee=_Stub(),
        update_employee=_Stub(),
        tokens=_Stub(),
        change_password=_Stub(),
        authenticator=authenticator or _Stub(principal),
        terminate_employee=_Stub(),
        reinstate_employee=_Stub(),
        override_permissions=override_stub,
    )


def _list(controller: EmployeeController, with_permissions: str | None):
    return controller.list(
        "Bearer t",
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        with_permissions,
    )


def _body(response) -> dict:
    return json.loads(response.body)


def test_with_permissions_absent_defaults_to_false_and_omits_key():
    stub = _ListStub(_result())
    response = _list(_controller(stub), None)

    assert stub.received_command.with_permissions is False
    entry = _body(response)["data"]["employees"][0]
    assert "permissions" not in entry


def test_with_permissions_true_parses_bool_and_includes_key():
    permissions = {1: {"read.employee.local": True}}
    stub = _ListStub(_result(permissions=permissions))
    response = _list(_controller(stub), "true")

    assert stub.received_command.with_permissions is True
    entry = _body(response)["data"]["employees"][0]
    assert entry["permissions"] == {"read.employee.local": True}


def test_with_permissions_false_parses_bool_and_omits_key():
    stub = _ListStub(_result())
    response = _list(_controller(stub), "false")

    assert stub.received_command.with_permissions is False
    entry = _body(response)["data"]["employees"][0]
    assert "permissions" not in entry


@pytest.mark.parametrize("invalid", ["yes", "1", "True", "TRUE", "nope"])
def test_with_permissions_invalid_string_is_rejected(invalid):
    stub = _ListStub(_result())
    response = _list(_controller(stub), invalid)

    assert response.status_code == 400
    assert _body(response)["error"]["code"] == "INVALID_REQUEST"
    assert stub.received_command is None


def test_override_permissions_success_returns_permissions_envelope():
    permissions = {"read.employee.local": True, "write.incident": False}
    stub = _Stub(permissions)
    controller = _override_controller(stub)

    response = controller.override_permissions(
        "Bearer t", 2, {"denied_permissions": ["write.incident"]}
    )

    assert response.status_code == 200
    body = _body(response)
    assert body["success"] is True
    assert body["data"]["permissions"] == permissions


def test_override_permissions_access_denied_is_mapped():
    stub = _RaisingStub(AccessDeniedError("caller lacks permission"))
    controller = _override_controller(stub)

    response = controller.override_permissions(
        "Bearer t", 2, {"denied_permissions": []}
    )

    assert response.status_code == 403
    assert _body(response)["error"]["code"] == "FORBIDDEN"


def test_override_permissions_not_found_is_mapped():
    stub = _RaisingStub(EmployeeNotFoundError("employee does not exist"))
    controller = _override_controller(stub)

    response = controller.override_permissions(
        "Bearer t", 999, {"denied_permissions": []}
    )

    assert response.status_code == 404
    assert _body(response)["error"]["code"] == "NOT_FOUND"


@pytest.mark.parametrize(
    "exc",
    [
        UnknownPermissionError("unknown permission"),
        TargetRoleNotSupportedError("target is not a coordinator"),
        PermissionNotDeniableError("permission is not deniable"),
        SelfPermissionChangeError("cannot change own permissions"),
    ],
)
def test_override_permissions_validation_error_is_400_invalid_request(exc):
    stub = _RaisingStub(exc)
    controller = _override_controller(stub)

    response = controller.override_permissions(
        "Bearer t", 2, {"denied_permissions": ["bogus"]}
    )

    assert response.status_code == 400
    assert _body(response)["error"]["code"] == "INVALID_REQUEST"


def test_override_permissions_authentication_error_is_mapped():
    stub = _Stub()
    controller = _override_controller(
        stub, authenticator=_RaisingStub(AuthenticationError("invalid credentials"))
    )

    response = controller.override_permissions(
        "Bearer bad-token", 2, {"denied_permissions": []}
    )

    assert response.status_code == 401
    assert _body(response)["error"]["code"] == "UNAUTHENTICATED"
