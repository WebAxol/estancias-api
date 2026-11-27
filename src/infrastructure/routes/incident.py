from typing import Any

from fastapi import APIRouter, Body, Header, Query

from src.infrastructure.controllers.http_common import permission_extra
from src.infrastructure.controllers.incident_http import IncidentController


def build_incident_router(controller: IncidentController) -> APIRouter:
    router = APIRouter(prefix="/incident", tags=["incident"])

    @router.get("", openapi_extra=permission_extra("read.incident.*"))
    def list_incidents(
        authorization: str | None = Header(None),
        subsidiary_id: str | None = Query(None),
        registered_by: str | None = Query(None),
        employee_id: str | None = Query(None),
        incident_type_id: str | None = Query(None),
        date_from: str | None = Query(None, alias="from"),
        date_to: str | None = Query(None, alias="to"),
        limit: str | None = Query(None),
        offset: str | None = Query(None),
    ):
        return controller.list(
            authorization, subsidiary_id, registered_by, employee_id,
            incident_type_id, date_from, date_to, limit, offset,
        )

    @router.post("", openapi_extra=permission_extra("write.incident.local"))
    def record_incident(
        authorization: str | None = Header(None),
        body: dict[str, Any] = Body(...),
    ):
        return controller.record(authorization, body)

    return router
