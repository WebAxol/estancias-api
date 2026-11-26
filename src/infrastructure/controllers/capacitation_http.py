from typing import Any

from fastapi.responses import JSONResponse

from src.application.capacitation.assign.assign_command import (
    AssignCapacitationCommand,
)
from src.application.capacitation.assign.assign_usecase import (
    AssignCapacitationUseCase,
)
from src.application.capacitation.create.create_command import (
    CreateCapacitationCommand,
)
from src.application.capacitation.create.create_usecase import (
    CreateCapacitationUseCase,
)
from src.domain.models.capacitation import Capacitation
from src.domain.models.employee_capacitation import EmployeeCapacitation
from src.domain.ports.token_issuer import TokenIssuer
from src.infrastructure.controllers.http_common import authenticate_session, respond, success


def _capacitation_to_dict(capacitation: Capacitation) -> dict[str, Any]:
    return {
        "id": capacitation.id,
        "name": capacitation.name,
        "description": capacitation.description,
        "created_by": capacitation.metadata.created_by,
        "created_at": capacitation.metadata.created_at.isoformat(),
    }


def _assignment_to_dict(assignment: EmployeeCapacitation) -> dict[str, Any]:
    return {
        "id": assignment.id,
        "employee_id": assignment.employee_id,
        "capacitation_id": assignment.capacitation_id,
        "is_pending": assignment.is_pending,
        "assigned_by": assignment.metadata.created_by,
        "assigned_at": assignment.metadata.created_at.isoformat(),
    }


class CapacitationController:
    def __init__(
        self,
        create: CreateCapacitationUseCase,
        assign: AssignCapacitationUseCase,
        tokens: TokenIssuer,
    ) -> None:
        self._create = create
        self._assign = assign
        self._tokens = tokens

    def create(self, authorization: str | None, body: dict[str, Any]) -> JSONResponse:
        def action() -> JSONResponse:
            session = authenticate_session(self._tokens, authorization)
            command = CreateCapacitationCommand(
                session=session,
                name=body.get("name"),
                description=body.get("description"),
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
            session = authenticate_session(self._tokens, authorization)
            command = AssignCapacitationCommand(
                session=session,
                capacitation_id=body.get("capacitation_id"),
                employee_id=body.get("employee_id"),
            )
            assignment = self._assign.execute(command)
            return success(
                "capacitation assigned",
                {"assignment": _assignment_to_dict(assignment)},
                201,
            )

        return respond(action)
