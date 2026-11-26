from typing import Any

from fastapi.responses import JSONResponse

from src.application.incident.list.list_command import ListIncidentsCommand
from src.application.incident.list.list_usecase import ListIncidentsUseCase
from src.application.incident.record.record_command import RecordIncidentCommand
from src.application.incident.record.record_usecase import RecordIncidentUseCase
from src.domain.models.incident import Incident
from src.domain.ports.token_issuer import TokenIssuer
from src.infrastructure.controllers.http_common import authenticate_session, respond, success


def _incident_to_dict(incident: Incident) -> dict[str, Any]:
    return {
        "id": incident.id,
        "incident_type_id": incident.incident_type_id,
        "employee_ids": list(incident.employee_ids),
        "registered_by": incident.metadata.created_by,
        "registered_at": incident.metadata.created_at.isoformat(),
    }


class IncidentController:
    def __init__(
        self,
        record: RecordIncidentUseCase,
        list_incidents: ListIncidentsUseCase,
        tokens: TokenIssuer,
    ) -> None:
        self._record = record
        self._list = list_incidents
        self._tokens = tokens

    def record(self, authorization: str | None, body: dict[str, Any]) -> JSONResponse:
        def action() -> JSONResponse:
            session = authenticate_session(self._tokens, authorization)
            command = RecordIncidentCommand(
                session=session,
                incident_type_id=body.get("incident_type_id"),
                employee_ids=body.get("employee_ids"),
            )
            incident = self._record.execute(command)
            return success(
                "incident recorded", {"incident": _incident_to_dict(incident)}, 201
            )

        return respond(action)

    def list(self, authorization: str | None) -> JSONResponse:
        def action() -> JSONResponse:
            session = authenticate_session(self._tokens, authorization)
            incidents = self._list.execute(ListIncidentsCommand(session=session))
            return success(
                "incidents listed",
                {"incidents": [_incident_to_dict(i) for i in incidents]},
            )

        return respond(action)
