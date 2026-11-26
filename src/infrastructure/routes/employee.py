from typing import Any

from fastapi import APIRouter, Body, Header, Query

from src.infrastructure.controllers.employee_http import EmployeeController
from src.infrastructure.controllers.http_common import permission_extra


def build_employee_router(controller: EmployeeController) -> APIRouter:
    router = APIRouter(prefix="/employee", tags=["employee"])

    @router.get("")
    def list_employees(
        authorization: str | None = Header(None),
        subsidiary_id: str | None = Query(None),
    ):
        return controller.list(authorization, subsidiary_id)

    @router.post("", openapi_extra=permission_extra("write.employee.*"))
    def register_employee(
        authorization: str | None = Header(None),
        body: dict[str, Any] = Body(...),
    ):
        return controller.register(authorization, body)

    @router.put("/me/password", openapi_extra=permission_extra("auth"))
    def change_password(
        authorization: str | None = Header(None),
        body: dict[str, Any] = Body(...),
    ):
        return controller.change_password(authorization, body)

    return router
