from typing import Any

from fastapi import APIRouter, Body, Header

from src.infrastructure.controllers.capacitation_http import CapacitationController


def build_capacitation_router(controller: CapacitationController) -> APIRouter:
    router = APIRouter(prefix="/capacitation", tags=["capacitation"])

    @router.post("")
    def create_capacitation(
        authorization: str | None = Header(None),
        body: dict[str, Any] = Body(...),
    ):
        return controller.create(authorization, body)

    @router.post("/assignment")
    def assign_capacitation(
        authorization: str | None = Header(None),
        body: dict[str, Any] = Body(...),
    ):
        return controller.assign(authorization, body)

    return router
