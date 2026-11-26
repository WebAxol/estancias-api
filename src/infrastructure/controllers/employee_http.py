from typing import Any

from fastapi.responses import JSONResponse

from src.application.employee.password.change.change_command import (
    ChangePasswordCommand,
)
from src.application.employee.password.change.change_usecase import (
    ChangePasswordUseCase,
)
from src.application.employee.list.list_command import ListEmployeesCommand
from src.application.employee.list.list_usecase import ListEmployeesUseCase
from src.application.employee.register.register_command import RegisterEmployeeCommand
from src.application.employee.register.register_usecase import RegisterEmployeeUseCase
from src.application.session.authenticate.authenticate_usecase import AuthenticateUseCase
from src.domain.models.employee import Employee
from src.domain.ports.token_issuer import TokenIssuer
from src.infrastructure.controllers.http_common import (
    authenticate,
    authenticate_session,
    respond,
    success,
)


def _employee_to_dict(employee: Employee) -> dict[str, Any]:
    return {
        "id": employee.id,
        "name": employee.name,
        "email": employee.email,
        "role_id": employee.role_id,
        "subsidiary_id": employee.subsidiary_id,
        "room_id": employee.room_id,
        "schedule_id": employee.schedule_id,
    }


def _parse_optional_int(raw: str | None) -> int | str | None:
    """Return an int when `raw` is one. Otherwise return it unchanged so the command rejects it."""
    if raw is None:
        return None
    try:
        return int(raw)
    except ValueError:
        return raw


class EmployeeController:
    def __init__(
        self,
        register: RegisterEmployeeUseCase,
        list_employees: ListEmployeesUseCase,
        tokens: TokenIssuer,
        change_password: ChangePasswordUseCase,
        authenticator: AuthenticateUseCase,
    ) -> None:
        self._change_password = change_password
        self._authenticator = authenticator
        self._register = register
        self._list = list_employees
        self._tokens = tokens

    def register(self, authorization: str | None, body: dict[str, Any]) -> JSONResponse:
        def action() -> JSONResponse:
            session = authenticate_session(self._tokens, authorization)
            command = RegisterEmployeeCommand(
                session=session,
                name=body.get("name"),
                email=body.get("email"),
                password=body.get("password"),
                role_id=body.get("role_id"),
                subsidiary_id=body.get("subsidiary_id"),
            )
            employee = self._register.execute(command)
            return success(
                "employee registered", {"employee": _employee_to_dict(employee)}, 201
            )

        return respond(action)

    def list(self, authorization: str | None, subsidiary_id: str | None) -> JSONResponse:
        def action() -> JSONResponse:
            session = authenticate_session(self._tokens, authorization)
            command = ListEmployeesCommand(
                session=session, subsidiary_id=_parse_optional_int(subsidiary_id)
            )
            employees = self._list.execute(command)
            return success(
                "employees listed",
                {"employees": [_employee_to_dict(e) for e in employees]},
            )

        return respond(action)

    def change_password(
        self, authorization: str | None, body: dict[str, Any]
    ) -> JSONResponse:
        def action() -> JSONResponse:
            principal = authenticate(self._authenticator, authorization)
            self._change_password.execute(
                ChangePasswordCommand(
                    principal=principal,
                    current_password=body.get("current_password"),
                    new_password=body.get("new_password"),
                )
            )
            return success("password changed")

        return respond(action)
