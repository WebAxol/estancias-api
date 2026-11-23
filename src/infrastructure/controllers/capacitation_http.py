from typing import Any

from fastapi.responses import JSONResponse

from src.application.capacitation.create.create_command import (
    CreateCapacitationCommand,
)
from src.application.capacitation.create.create_usecase import (
    CreateCapacitationUseCase,
)
from src.domain.models.capacitation import Capacitation
from src.domain.ports.token_issuer import TokenIssuer
from src.infrastructure.controllers.http_common import authenticate, respond, success


def _capacitation_to_dict(capacitation: Capacitation) -> dict[str, Any]:
    return {
        "id": capacitation.id,
        "name": capacitation.name,
        "description": capacitation.description,
        "created_by": capacitation.metadata.created_by,
        "created_at": capacitation.metadata.created_at.isoformat(),
    }


class CapacitationController:
    def __init__(self, create: CreateCapacitationUseCase, tokens: TokenIssuer) -> None:
        self._create = create
        self._tokens = tokens

    def create(self, authorization: str | None, body: dict[str, Any]) -> JSONResponse:
        def action() -> JSONResponse:
            session = authenticate(self._tokens, authorization)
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
