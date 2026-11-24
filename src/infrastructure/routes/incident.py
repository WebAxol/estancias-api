from typing import Any

from fastapi import APIRouter, Body, Header

from src.infrastructure.controllers.incident_http import IncidentController


def build_incident_router(controller: IncidentController) -> APIRouter:
    router = APIRouter(prefix="/incident", tags=["incident"])

    @router.get("")
    def list_incidents(authorization: str | None = Header(None)):
        return controller.list(authorization)

    @router.post("")
    def record_incident(
        authorization: str | None = Header(None),
        body: dict[str, Any] = Body(...),
    ):
        return controller.record(authorization, body)

    return router
