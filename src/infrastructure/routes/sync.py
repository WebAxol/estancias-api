from typing import Any

from fastapi import APIRouter, Body, Header

from src.infrastructure.controllers.http_common import permission_extra
from src.infrastructure.controllers.sync_http import SyncController


def build_sync_router(controller: SyncController) -> APIRouter:
    router = APIRouter(prefix="/sync", tags=["sync"])

    # Each item is checked against the permission of its single endpoint.
    @router.post("", openapi_extra=permission_extra("per item"))
    def sync(
        authorization: str | None = Header(None),
        body: dict[str, Any] = Body(...),
    ):
        return controller.sync(authorization, body)

    return router
