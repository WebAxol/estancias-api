from datetime import date
from typing import Any

from fastapi.responses import JSONResponse

from src.application.capacitation.assign.assign_command import (
    AssignCapacitationCommand,
)
from src.application.capacitation.assign.assign_usecase import (
    AssignCapacitationUseCase,
)
from src.application.capacitation.assignment.list.list_command import (
    ListAssignmentsCommand,
)
from src.application.capacitation.assignment.list.list_usecase import (
    ListAssignmentsUseCase,
)
from src.application.capacitation.create.create_command import (
    CreateCapacitationCommand,
)
from src.application.capacitation.create.create_usecase import (
    CreateCapacitationUseCase,
)
from src.application.capacitation.get.get_command import GetCapacitationCommand
from src.application.capacitation.get.get_usecase import GetCapacitationUseCase
from src.application.capacitation.list.list_command import ListCapacitationsCommand
from src.application.capacitation.list.list_usecase import ListCapacitationsUseCase
from src.application.capacitation.me.complete.complete_command import (
    CompleteMyAssignmentCommand,
)
from src.application.capacitation.me.complete.complete_usecase import (
    CompleteMyAssignmentUseCase,
)
from src.application.capacitation.me.get.get_command import GetMyAssignmentCommand
from src.application.capacitation.me.get.get_usecase import GetMyAssignmentUseCase
from src.application.capacitation.me.list.list_command import ListMyAssignmentsCommand
from src.application.capacitation.me.list.list_usecase import ListMyAssignmentsUseCase
from src.application.errors import InvalidCommandError
from src.application.session.authenticate.authenticate_usecase import AuthenticateUseCase
from src.domain.models.capacitation import Capacitation
from src.domain.models.capacitation_view import AssignmentView, CapacitationView
from src.domain.models.employee_capacitation import EmployeeCapacitation
from src.infrastructure.controllers.employee_http import (
    _parse_int_with_default,
    _parse_optional_int,
)
from src.infrastructure.controllers.http_common import (
    authenticate,
    respond,
    success,
)


def _capacitation_to_dict(capacitation: Capacitation) -> dict[str, Any]:
    return {
        "id": capacitation.id,
        "name": capacitation.name,
        "description": capacitation.description,
        "subsidiary_id": capacitation.subsidiary_id,
        "starts_at": None if capacitation.starts_at is None else capacitation.starts_at.isoformat(),
        "due_at": None if capacitation.due_at is None else capacitation.due_at.isoformat(),
        "created_by": capacitation.metadata.created_by,
        "created_at": capacitation.metadata.created_at.isoformat(),
    }


def _view_to_dict(view: CapacitationView) -> dict[str, Any]:
    data = _capacitation_to_dict(view.capacitation)
    data["created_by_name"] = view.created_by_name
    return data


def _parse_date(value: Any, name: str) -> date | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise InvalidCommandError(f"{name} must be YYYY-MM-DD")
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise InvalidCommandError(f"{name} must be YYYY-MM-DD") from None


def _assignment_to_dict(assignment: EmployeeCapacitation) -> dict[str, Any]:
    return {
        "id": assignment.id,
        "employee_id": assignment.employee_id,
        "capacitation_id": assignment.capacitation_id,
        "is_pending": assignment.is_pending,
        "due_at": None if assignment.due_at is None else assignment.due_at.isoformat(),
        "assigned_by": assignment.metadata.created_by,
        "assigned_at": assignment.metadata.created_at.isoformat(),
    }


def _assignment_view_to_dict(view: AssignmentView) -> dict[str, Any]:
    data = _assignment_to_dict(view.assignment)
    data["accredited_at"] = (
        None if view.assignment.accredited_at is None
        else view.assignment.accredited_at.isoformat()
    )
    data["employee_name"] = view.employee_name
    data["capacitation_name"] = view.capacitation_name
    data["course_due_at"] = (
        None if view.course_due_at is None else view.course_due_at.isoformat()
    )
    data["overdue"] = view.overdue
    return data


def _parse_optional_bool(raw: str | None, name: str) -> bool | None:
    if raw is None:
        return None
    if raw == "true":
        return True
    if raw == "false":
        return False
    raise InvalidCommandError(f"{name} must be true or false")


class CapacitationController:
    def __init__(
        self,
        create: CreateCapacitationUseCase,
        assign: AssignCapacitationUseCase,
        list_capacitations: ListCapacitationsUseCase,
        get_capacitation: GetCapacitationUseCase,
        list_assignments: ListAssignmentsUseCase,
        list_mine: ListMyAssignmentsUseCase,
        get_mine: GetMyAssignmentUseCase,
        complete_mine: CompleteMyAssignmentUseCase,
        authenticator: AuthenticateUseCase,
    ) -> None:
        self._create = create
        self._assign = assign
        self._list = list_capacitations
        self._get = get_capacitation
        self._list_assignments = list_assignments
        self._list_mine = list_mine
        self._get_mine = get_mine
        self._complete_mine = complete_mine
        self._authenticator = authenticator

    def create(self, authorization: str | None, body: dict[str, Any]) -> JSONResponse:
        def action() -> JSONResponse:
            principal = authenticate(self._authenticator, authorization)
            command = CreateCapacitationCommand(
                principal=principal,
                name=body.get("name"),
                description=body.get("description"),
                starts_at=_parse_date(body.get("starts_at"), "starts_at"),
                due_at=_parse_date(body.get("due_at"), "due_at"),
                subsidiary_id=body.get("subsidiary_id"),
            )
            capacitation = self._create.execute(command)
            return success(
                "capacitation created",
                {"capacitation": _capacitation_to_dict(capacitation)},
                201,
            )

        return respond(action)

    def assign(self, authorization: str | None, body: dict[str, Any]) -> JSONResponse:
        def action() -> JSONResponse:
            principal = authenticate(self._authenticator, authorization)
            command = AssignCapacitationCommand(
                principal=principal,
                capacitation_id=body.get("capacitation_id"),
                employee_id=body.get("employee_id"),
                due_at=_parse_date(body.get("due_at"), "due_at"),
            )
            assignment = self._assign.execute(command)
            return success(
                "capacitation assigned",
                {"assignment": _assignment_to_dict(assignment)},
                201,
            )

        return respond(action)

    def list(self, authorization: str | None, subsidiary_id: str | None) -> JSONResponse:
        def action() -> JSONResponse:
            principal = authenticate(self._authenticator, authorization)
            views = self._list.execute(
                ListCapacitationsCommand(
                    principal=principal,
                    subsidiary_id=_parse_optional_int(subsidiary_id),
                )
            )
            return success(
                "capacitations listed",
                {"capacitations": [_view_to_dict(v) for v in views]},
            )

        return respond(action)

    def get(self, authorization: str | None, capacitation_id: str) -> JSONResponse:
        def action() -> JSONResponse:
            principal = authenticate(self._authenticator, authorization)
            view = self._get.execute(
                GetCapacitationCommand(
                    principal=principal,
                    capacitation_id=_parse_optional_int(capacitation_id),
                )
            )
            return success("capacitation found", {"capacitation": _view_to_dict(view)})

        return respond(action)

    def list_assignments(
        self,
        authorization: str | None,
        subsidiary_id: str | None,
        capacitation_id: str | None,
        employee_id: str | None,
        is_pending: str | None,
        overdue: str | None,
        limit: str | None,
        offset: str | None,
    ) -> JSONResponse:
        def action() -> JSONResponse:
            principal = authenticate(self._authenticator, authorization)
            result = self._list_assignments.execute(
                ListAssignmentsCommand(
                    principal=principal,
                    subsidiary_id=_parse_optional_int(subsidiary_id),
                    capacitation_id=_parse_optional_int(capacitation_id),
                    employee_id=_parse_optional_int(employee_id),
                    is_pending=_parse_optional_bool(is_pending, "is_pending"),
                    overdue=_parse_optional_bool(overdue, "overdue"),
                    limit=_parse_int_with_default(limit, 200),
                    offset=_parse_int_with_default(offset, 0),
                )
            )
            return success(
                "assignments listed",
                {
                    "assignments": [_assignment_view_to_dict(v) for v in result.items],
                    "total": result.total,
                },
            )

        return respond(action)

    def list_mine(self, authorization: str | None, pending: str | None) -> JSONResponse:
        def action() -> JSONResponse:
            principal = authenticate(self._authenticator, authorization)
            flag = _parse_optional_bool(pending, "pending")
            views = self._list_mine.execute(
                ListMyAssignmentsCommand(
                    principal=principal, pending=True if flag is None else flag
                )
            )
            return success(
                "assignments listed",
                {"assignments": [_assignment_view_to_dict(v) for v in views]},
            )

        return respond(action)

    def get_mine(self, authorization: str | None, assignment_id: str) -> JSONResponse:
        def action() -> JSONResponse:
            principal = authenticate(self._authenticator, authorization)
            view = self._get_mine.execute(
                GetMyAssignmentCommand(
                    principal=principal,
                    assignment_id=_parse_optional_int(assignment_id),
                )
            )
            return success(
                "assignment found", {"assignment": _assignment_view_to_dict(view)}
            )

        return respond(action)

    def complete_mine(
        self, authorization: str | None, assignment_id: str
    ) -> JSONResponse:
        def action() -> JSONResponse:
            principal = authenticate(self._authenticator, authorization)
            view = self._complete_mine.execute(
                CompleteMyAssignmentCommand(
                    principal=principal,
                    assignment_id=_parse_optional_int(assignment_id),
                )
            )
            return success(
                "assignment completed", {"assignment": _assignment_view_to_dict(view)}
            )

        return respond(action)
