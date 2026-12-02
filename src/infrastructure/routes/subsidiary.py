from typing import Any

from fastapi import APIRouter, Body, Header, Query

from src.infrastructure.controllers.http_common import permission_extra
from src.infrastructure.controllers.subsidiary_http import SubsidiaryController


def build_subsidiary_router(controller: SubsidiaryController) -> APIRouter:
    router = APIRouter(tags=["subsidiary"])

    @router.get("/subsidiary", openapi_extra=permission_extra("read.employee.*"))
    def list_subsidiaries(authorization: str | None = Header(None)):
        return controller.list(authorization)

    @router.get("/subsidiary/me", openapi_extra=permission_extra("read.employee.*"))
    def get_subsidiary(authorization: str | None = Header(None)):
        return controller.get(authorization)
    @router.get("/room", openapi_extra=permission_extra("read.employee.*"))
    def list_rooms(
        authorization: str | None = Header(None),
        subsidiary_id: str | None = Query(None),
    ):
        return controller.list_rooms(authorization, subsidiary_id)

    @router.post("/room", openapi_extra=permission_extra("write.employee.*"))
    def create_room(
        authorization: str | None = Header(None),
        body: dict[str, Any] = Body(...),
    ):
        return controller.create_room(authorization, body)

    @router.patch("/room/{room_id}", openapi_extra=permission_extra("write.employee.*"))
    def update_room(
        authorization: str | None = Header(None),
        room_id: int = ...,
        body: dict[str, Any] = Body(...),
    ):
        return controller.update_room(authorization, room_id, body)

    return router
