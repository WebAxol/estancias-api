from datetime import date
from typing import Any
from uuid import UUID

from fastapi.responses import JSONResponse

from src.application.errors import InvalidCommandError
from src.application.incident.list.list_command import ListIncidentsCommand
from src.application.incident.list.list_usecase import ListIncidentsUseCase
from src.application.incident.record.record_command import RecordIncidentCommand
from src.application.incident.record.record_usecase import RecordIncidentUseCase
from src.application.session.authenticate.authenticate_usecase import AuthenticateUseCase
from src.domain.models.incident import Incident
from src.domain.models.incident_view import IncidentView
from src.infrastructure.controllers.attendance_http import (
    _parse_client_uuid,
    _parse_occurred_at,
)
from src.infrastructure.controllers.employee_http import (
    _view_to_dict as _employee_view_to_dict,
    _parse_int_with_default,
    _parse_optional_int,
)
from src.infrastructure.controllers.http_common import authenticate, respond, success


def _incident_to_dict(incident: Incident) -> dict[str, Any]:
    return {
        "id": incident.id,
        "incident_type_id": incident.incident_type_id,
        "description": incident.description,
        "employee_ids": list(incident.employee_ids),
        "registered_by": incident.metadata.created_by,
        "registered_at": incident.metadata.created_at.isoformat(),
        "occurred_at": None if incident.occurred_at is None else incident.occurred_at.isoformat(),
        "subsidiary_id": incident.subsidiary_id,
        "client_uuid": None if incident.client_uuid is None else str(incident.client_uuid),
    }


def _view_to_dict(view: IncidentView) -> dict[str, Any]:
    data = _incident_to_dict(view.incident)
    del data["employee_ids"]
    data.update(
        incident_type_name=view.incident_type_name,
        registered_by_name=view.registered_by_name,
        employees=[_employee_view_to_dict(e) for e in view.employees],
    )
    return data


def _parse_date(raw: str | None, name: str) -> date | None:
    if raw is None:
        return None
    try:
        return date.fromisoformat(raw)
    except ValueError:
        raise InvalidCommandError(f"{name} must be YYYY-MM-DD") from None


class IncidentController:
    def __init__(
        self,
        record: RecordIncidentUseCase,
        list_incidents: ListIncidentsUseCase,
        authenticator: AuthenticateUseCase,
    ) -> None:
        self._record = record
        self._list = list_incidents
        self._authenticator = authenticator

    def record(self, authorization: str | None, body: dict[str, Any]) -> JSONResponse:
        def action() -> JSONResponse:
            principal = authenticate(self._authenticator, authorization)
            result = self._record.execute(
                RecordIncidentCommand(
                    principal=principal,
                    incident_type_id=body.get("incident_type_id"),
                    employee_ids=body.get("employee_ids"),
                    description=body.get("description"),
                    occurred_at=_parse_occurred_at(body.get("occurred_at")),
                    client_uuid=_parse_client_uuid(body.get("client_uuid")),
                )
            )
            data = {"incident": _incident_to_dict(result.incident)}
            if result.duplicate:
                return success("incident already recorded", data)
            return success("incident recorded", data, 201)

        return respond(action)

    def list(
        self,
        authorization: str | None,
        subsidiary_id: str | None,
        registered_by: str | None,
        employee_id: str | None,
        incident_type_id: str | None,
        date_from: str | None,
        date_to: str | None,
        limit: str | None,
        offset: str | None,
    ) -> JSONResponse:
        def action() -> JSONResponse:
            principal = authenticate(self._authenticator, authorization)
            result = self._list.execute(
                ListIncidentsCommand(
                    principal=principal,
                    subsidiary_id=_parse_optional_int(subsidiary_id),
                    registered_by=_parse_optional_int(registered_by),
                    employee_id=_parse_optional_int(employee_id),
                    incident_type_id=_parse_optional_int(incident_type_id),
                    date_from=_parse_date(date_from, "from"),
                    date_to=_parse_date(date_to, "to"),
                    limit=_parse_int_with_default(limit, 200),
                    offset=_parse_int_with_default(offset, 0),
                )
            )
            return success(
                "incidents listed",
                {
                    "incidents": [_view_to_dict(v) for v in result.items],
                    "total": result.total,
                },
            )

        return respond(action)
