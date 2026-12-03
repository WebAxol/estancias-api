from datetime import date
from typing import Any

from fastapi.responses import JSONResponse

from src.application.employee.password.change.change_command import (
    ChangePasswordCommand,
)
from src.application.employee.password.change.change_usecase import (
    ChangePasswordUseCase,
)
from src.application.employee.get.get_command import GetEmployeeCommand
from src.application.employee.get.get_usecase import GetEmployeeUseCase
from src.application.employee.list.list_command import ListEmployeesCommand
from src.application.employee.list.list_usecase import ListEmployeesUseCase
from src.application.employee.update.update_command import UpdateEmployeeCommand
from src.application.employee.update.update_usecase import UpdateEmployeeUseCase
from src.application.employee.register.register_command import RegisterEmployeeCommand
from src.application.employee.register.register_usecase import RegisterEmployeeUseCase
from src.application.employee.terminate.terminate_command import (
    TerminateEmployeeCommand,
)
from src.application.employee.terminate.terminate_usecase import (
    TerminateEmployeeUseCase,
)
from src.application.employee.reinstate.reinstate_command import (
    ReinstateEmployeeCommand,
)
from src.application.employee.reinstate.reinstate_usecase import (
    ReinstateEmployeeUseCase,
)
from src.application.employee.permission.override.override_command import (
    OverrideDeniedPermissionsCommand,
)
from src.application.employee.permission.override.override_usecase import (
    OverrideDeniedPermissionsUseCase,
)
from src.application.employee.schedule.read.read_command import ReadMyScheduleCommand
from src.application.employee.schedule.read.read_usecase import ReadMyScheduleUseCase
from src.application.errors import InvalidCommandError
from src.infrastructure.controllers.catalog_http import schedule_to_dict
from src.application.session.authenticate.authenticate_usecase import AuthenticateUseCase
from src.domain.models.employee import Employee
from src.domain.models.employee_view import EmployeeView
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


def _view_to_dict(view: EmployeeView) -> dict[str, Any]:
    e = view.employee
    return {
        "id": e.id,
        "name": e.name,
        "email": e.email,
        "role_id": e.role_id,
        "role_name": view.role_name.value,
        "role_alias": view.role_alias,
        "personnel_type": view.personnel_type_name,
        "subsidiary_id": e.subsidiary_id,
        "room_id": e.room_id,
        "schedule_id": e.schedule_id,
        "hired_at": e.hired_at.isoformat() if e.hired_at else None,
        "terminated_at": e.terminated_at.isoformat() if e.terminated_at else None,
    }


def _parse_optional_date(raw: Any) -> date | Any:
    """Return a date when `raw` is an ISO date string. Otherwise return it unchanged so the command rejects it."""
    if raw is None or not isinstance(raw, str):
        return raw
    try:
        return date.fromisoformat(raw)
    except ValueError:
        return raw


def _parse_optional_int(raw: str | None) -> int | str | None:
    """Return an int when `raw` is one. Otherwise return it unchanged so the command rejects it."""
    if raw is None:
        return None
    try:
        return int(raw)
    except ValueError:
        return raw


def _parse_int_with_default(raw: str | None, default: int) -> int | str:
    """Return an int when `raw` is one, or default when `raw` is None. Otherwise return it unchanged so the command rejects it."""
    if raw is None:
        return default
    try:
        return int(raw)
    except ValueError:
        return raw


def _parse_bool(raw: str | None, default: bool = True) -> bool:
    """Return True/False when `raw` is 'true'/'false', or `default` when `raw` is None.

    Any other value is rejected as an invalid command, surfaced by `respond()` as
    `400 INVALID_REQUEST`.
    """
    if raw is None:
        return default
    if raw == "true":
        return True
    if raw == "false":
        return False
    raise InvalidCommandError("value must be 'true' or 'false'")


class EmployeeController:
    def __init__(
        self,
        register: RegisterEmployeeUseCase,
        list_employees: ListEmployeesUseCase,
        get_employee: GetEmployeeUseCase,
        update_employee: UpdateEmployeeUseCase,
        tokens: TokenIssuer,
        change_password: ChangePasswordUseCase,
        authenticator: AuthenticateUseCase,
        terminate_employee: TerminateEmployeeUseCase,
        reinstate_employee: ReinstateEmployeeUseCase,
        read_my_schedule: ReadMyScheduleUseCase | None = None,
        override_permissions: OverrideDeniedPermissionsUseCase | None = None,
    ) -> None:
        self._read_my_schedule = read_my_schedule
        self._change_password = change_password
        self._authenticator = authenticator
        self._register = register
        self._list = list_employees
        self._get = get_employee
        self._update = update_employee
        self._tokens = tokens
        self._terminate = terminate_employee
        self._reinstate = reinstate_employee
        self._override_permissions = override_permissions

    def register(self, authorization: str | None, body: dict[str, Any]) -> JSONResponse:
        def action() -> JSONResponse:
            principal = authenticate(self._authenticator, authorization)
            command = RegisterEmployeeCommand(
                principal=principal,
                name=body.get("name"),
                email=body.get("email"),
                password=body.get("password"),
                role_id=body.get("role_id"),
                personnel_type_id=body.get("personnel_type_id"),
                room_id=body.get("room_id"),
                schedule_id=body.get("schedule_id"),
                subsidiary_id=body.get("subsidiary_id"),
                hired_at=_parse_optional_date(body.get("hired_at")),
            )
            view = self._register.execute(command)
            return success(
                "employee registered", {"employee": _view_to_dict(view)}, 201
            )

        return respond(action)

    def list(
        self,
        authorization: str | None,
        subsidiary_id: str | None,
        room_id: str | None,
        personnel_type_id: str | None,
        role_id: str | None,
        active: str | None,
        limit: str | None,
        offset: str | None,
        with_permissions: str | None = None,
    ) -> JSONResponse:
        def action() -> JSONResponse:
            principal = authenticate(self._authenticator, authorization)
            command = ListEmployeesCommand(
                principal=principal,
                subsidiary_id=_parse_optional_int(subsidiary_id),
                room_id=_parse_optional_int(room_id),
                personnel_type_id=_parse_optional_int(personnel_type_id),
                role_id=_parse_optional_int(role_id),
                active=_parse_bool(active),
                limit=_parse_int_with_default(limit, 200),
                offset=_parse_int_with_default(offset, 0),
                with_permissions=_parse_bool(with_permissions, default=False),
            )
            result = self._list.execute(command)
            employees = []
            for v in result.page.items:
                entry = _view_to_dict(v)
                if command.with_permissions:
                    entry["permissions"] = result.permissions.get(v.employee.id)
                employees.append(entry)
            return success(
                "employees listed",
                {
                    "employees": employees,
                    "total": result.page.total,
                },
            )

        return respond(action)

    def get(self, authorization: str | None, employee_id: int) -> JSONResponse:
        def action() -> JSONResponse:
            principal = authenticate(self._authenticator, authorization)
            command = GetEmployeeCommand(principal=principal, employee_id=employee_id)
            view = self._get.execute(command)
            return success("employee retrieved", {"employee": _view_to_dict(view)})

        return respond(action)

    def update(
        self, authorization: str | None, employee_id: int, body: dict[str, Any]
    ) -> JSONResponse:
        def action() -> JSONResponse:
            principal = authenticate(self._authenticator, authorization)
            command = UpdateEmployeeCommand(
                principal=principal,
                employee_id=employee_id,
                name=body.get("name"),
                personnel_type_id=body.get("personnel_type_id"),
                room_id=body.get("room_id"),
                schedule_id=body.get("schedule_id"),
                role_id=body.get("role_id"),
                subsidiary_id=body.get("subsidiary_id"),
            )
            view = self._update.execute(command)
            return success("employee updated", {"employee": _view_to_dict(view)})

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

    def terminate(
        self, authorization: str | None, employee_id: int, body: dict[str, Any]
    ) -> JSONResponse:
        def action() -> JSONResponse:
            principal = authenticate(self._authenticator, authorization)
            command = TerminateEmployeeCommand(
                principal=principal,
                employee_id=employee_id,
                reason=body.get("reason"),
                terminated_at=_parse_optional_date(body.get("terminated_at")),
            )
            view = self._terminate.execute(command)
            return success("employee terminated", {"employee": _view_to_dict(view)})

        return respond(action)

    def reinstate(
        self, authorization: str | None, employee_id: int
    ) -> JSONResponse:
        def action() -> JSONResponse:
            principal = authenticate(self._authenticator, authorization)
            command = ReinstateEmployeeCommand(
                principal=principal,
                employee_id=employee_id,
            )
            view = self._reinstate.execute(command)
            return success("employee reinstated", {"employee": _view_to_dict(view)})

        return respond(action)

    def override_permissions(
        self, authorization: str | None, employee_id: int, body: dict[str, Any]
    ) -> JSONResponse:
        def action() -> JSONResponse:
            principal = authenticate(self._authenticator, authorization)
            command = OverrideDeniedPermissionsCommand(
                principal=principal,
                target_employee_id=employee_id,
                denied_permissions=body.get("denied_permissions"),
            )
            permissions = self._override_permissions.execute(command)
            return success("permissions overridden", {"permissions": permissions})

        return respond(action)

    def my_schedule(self, authorization: str | None) -> JSONResponse:
        def action() -> JSONResponse:
            principal = authenticate(self._authenticator, authorization)
            schedule = self._read_my_schedule.execute(ReadMyScheduleCommand(principal))
            return success(
                "schedule read",
                {"schedule": schedule_to_dict(schedule) if schedule else None},
            )
        return respond(action)
