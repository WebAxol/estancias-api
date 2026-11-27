from typing import Any
from fastapi.responses import JSONResponse
from src.application.coordinator.incidents.incidents_command import (
    CoordinatorIncidentsCommand,
)
from src.application.coordinator.incidents.incidents_usecase import (
    CoordinatorIncidentsUseCase,
)
from src.application.coordinator.list.list_command import ListCoordinatorsCommand
from src.application.coordinator.list.list_usecase import ListCoordinatorsUseCase
from src.application.session.authenticate.authenticate_usecase import AuthenticateUseCase
from src.domain.models.coordinator_summary import CoordinatorSummary
from src.infrastructure.controllers.employee_http import (
    _parse_int_with_default,
    _parse_optional_int,
    _view_to_dict,
)
from src.infrastructure.controllers.http_common import authenticate, respond, success
from src.infrastructure.controllers.incident_http import _view_to_dict as _incident_view_to_dict
def _summary_to_dict(summary: CoordinatorSummary) -> dict[str, Any]:
    data = _view_to_dict(summary.employee)
    data.update(
        incident_count=summary.incident_count,
        last_incident_at=(
            None if summary.last_incident_at is None
            else summary.last_incident_at.isoformat()
        ),
    )
    return data
class CoordinatorController:
    def __init__(
        self,
        list_coordinators: ListCoordinatorsUseCase,
        coordinator_incidents: CoordinatorIncidentsUseCase,
        authenticator: AuthenticateUseCase,
    ) -> None:
        self._list = list_coordinators
        self._incidents = coordinator_incidents
        self._authenticator = authenticator
    def list(
        self,
        authorization: str | None,
        subsidiary_id: str | None,
        limit: str | None,
        offset: str | None,
    ) -> JSONResponse:
        def action() -> JSONResponse:
            principal = authenticate(self._authenticator, authorization)
            result = self._list.execute(
                ListCoordinatorsCommand(
                    principal=principal,
                    subsidiary_id=_parse_optional_int(subsidiary_id),
                    limit=_parse_int_with_default(limit, 200),
                    offset=_parse_int_with_default(offset, 0),
                )
            )
            return success(
                "coordinators listed",
                {
                    "coordinators": [_summary_to_dict(s) for s in result.items],
                    "total": result.total,
                },
            )
        return respond(action)
    def incidents(
        self,
        authorization: str | None,
        coordinator_id: int,
        limit: str | None,
        offset: str | None,
    ) -> JSONResponse:
        def action() -> JSONResponse:
            principal = authenticate(self._authenticator, authorization)
            result = self._incidents.execute(
                CoordinatorIncidentsCommand(
                    principal=principal,
                    coordinator_id=coordinator_id,
                    limit=_parse_int_with_default(limit, 200),
                    offset=_parse_int_with_default(offset, 0),
                )
            )
            return success(
                "coordinator incidents listed",
                {
                    "incidents": [_incident_view_to_dict(v) for v in result.items],
                    "total": result.total,
                },
            )
        return respond(action)
