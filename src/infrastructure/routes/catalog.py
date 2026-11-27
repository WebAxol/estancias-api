from fastapi import APIRouter, Header
from src.domain.models.catalog import CatalogKind
from src.infrastructure.controllers.catalog_http import CatalogController
from src.infrastructure.controllers.http_common import permission_extra
def build_catalog_router(controller: CatalogController) -> APIRouter:
    router = APIRouter(tags=["catalog"])
    @router.get("/personnel-type", openapi_extra=permission_extra("auth"))
    def list_personnel_types(authorization: str | None = Header(None)):
        return controller.list(authorization, CatalogKind.PERSONNEL_TYPES, "personnel_types")
    @router.get("/role", openapi_extra=permission_extra("auth"))
    def list_roles(authorization: str | None = Header(None)):
        return controller.list(authorization, CatalogKind.ROLES, "roles")
    @router.get("/schedule", openapi_extra=permission_extra("auth"))
    def list_schedules(authorization: str | None = Header(None)):
        return controller.list(authorization, CatalogKind.SCHEDULES, "schedules")
    @router.get("/incident/type", openapi_extra=permission_extra("auth"))
    def list_incident_types(authorization: str | None = Header(None)):
        return controller.list(authorization, CatalogKind.INCIDENT_TYPES, "incident_types")

    return router
