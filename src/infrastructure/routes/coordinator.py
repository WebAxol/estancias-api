from fastapi import APIRouter, Header, Query
from src.infrastructure.controllers.coordinator_http import CoordinatorController
from src.infrastructure.controllers.http_common import permission_extra
def build_coordinator_router(controller: CoordinatorController) -> APIRouter:
    router = APIRouter(prefix="/coordinator", tags=["coordinator"])
    @router.get("", openapi_extra=permission_extra("read.coordinator.*"))
    def list_coordinators(
        authorization: str | None = Header(None),
        subsidiary_id: str | None = Query(None),
        limit: str | None = Query(None),
        offset: str | None = Query(None),
    ):
        return controller.list(authorization, subsidiary_id, limit, offset)
    @router.get("/{coordinator_id}/incident", openapi_extra=permission_extra("read.coordinator.*"))
    def list_coordinator_incidents(
        coordinator_id: int,
        authorization: str | None = Header(None),
        limit: str | None = Query(None),
        offset: str | None = Query(None),
    ):
        return controller.incidents(authorization, coordinator_id, limit, offset)
    return router
