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
        room_id: str | None = Query(None),
        personnel_type_id: str | None = Query(None),
        role_id: str | None = Query(None),
        active: str | None = Query(None),
        limit: str | None = Query(None),
        offset: str | None = Query(None),
        with_permissions: str | None = Query(None, alias="withPermissions"),
    ):
        return controller.list(
            authorization,
            subsidiary_id,
            room_id,
            personnel_type_id,
            role_id,
            active,
            limit,
            offset,
            with_permissions,
        )

    @router.get("/{employee_id}", openapi_extra=permission_extra("read.employee.*"))
    def get_employee(
        authorization: str | None = Header(None),
        employee_id: int = ...,
    ):
        return controller.get(authorization, employee_id)

    @router.patch("/{employee_id}", openapi_extra=permission_extra("write.employee.*"))
    def update_employee(
        authorization: str | None = Header(None),
        employee_id: int = ...,
        body: dict[str, Any] = Body(...),
    ):
        return controller.update(authorization, employee_id, body)

    @router.post("", openapi_extra=permission_extra("write.employee.*"))
    def register_employee(
        authorization: str | None = Header(None),
        body: dict[str, Any] = Body(...),
    ):
        return controller.register(authorization, body)

    @router.get("/me/schedule", openapi_extra=permission_extra("auth"))
    def my_schedule(authorization: str | None = Header(None)):
        return controller.my_schedule(authorization)
    @router.put("/me/password", openapi_extra=permission_extra("auth"))
    def change_password(
        authorization: str | None = Header(None),
        body: dict[str, Any] = Body(...),
    ):
        return controller.change_password(authorization, body)

    @router.post("/{employee_id}/termination", openapi_extra=permission_extra("write.employee.*"))
    def terminate_employee(
        authorization: str | None = Header(None),
        employee_id: int = ...,
        body: dict[str, Any] = Body(...),
    ):
        return controller.terminate(authorization, employee_id, body)

    @router.delete("/{employee_id}/termination", openapi_extra=permission_extra("write.employee.*"))
    def reinstate_employee(
        authorization: str | None = Header(None),
        employee_id: int = ...,
    ):
        return controller.reinstate(authorization, employee_id)

    @router.put(
        "/{employee_id}/permissions",
        openapi_extra=permission_extra("write.employee_permission"),
    )
    def override_employee_permissions(
        authorization: str | None = Header(None),
        employee_id: int = ...,
        body: dict[str, Any] = Body(...),
    ):
        # NOTE: `EmployeeController.override_permissions` is implemented in
        # task 12.2; this route wires to that controller method name.
        return controller.override_permissions(authorization, employee_id, body)

    return router
