from typing import Any

from fastapi import APIRouter, Body, Header, Query

from src.infrastructure.controllers.attendance_http import AttendanceController
from src.infrastructure.controllers.http_common import permission_extra


def build_attendance_router(controller: AttendanceController) -> APIRouter:
    router = APIRouter(prefix="/attendance", tags=["attendance"])

    @router.get("", openapi_extra=permission_extra("read.attendance.*"))
    def list_attendance(
        authorization: str | None = Header(None),
        date: str | None = Query(None),
        subsidiary_id: str | None = Query(None),
        room_id: str | None = Query(None),
    ):
        return controller.list(authorization, date, subsidiary_id, room_id)

    @router.get("/history", openapi_extra=permission_extra("read.attendance.*"))
    def attendance_history(
        authorization: str | None = Header(None),
        date_from: str | None = Query(None, alias="from"),
        date_to: str | None = Query(None, alias="to"),
        employee_id: str | None = Query(None),
        status: str | None = Query(None),
        room_id: str | None = Query(None),
        subsidiary_id: str | None = Query(None),
        limit: str | None = Query(None),
        offset: str | None = Query(None),
    ):
        return controller.history(
            authorization, date_from, date_to, employee_id, status,
            room_id, subsidiary_id, limit, offset,
        )

    @router.post("", openapi_extra=permission_extra("write.attendance.local"))
    def record_attendance(
        authorization: str | None = Header(None),
        body: dict[str, Any] = Body(...),
    ):
        return controller.record(authorization, body)

    @router.post("/exit", openapi_extra=permission_extra("write.attendance.local"))
    def exit_group(
        authorization: str | None = Header(None),
        body: dict[str, Any] = Body(...),
    ):
        return controller.exit_group(authorization, body)

    @router.post("/me", openapi_extra=permission_extra("write.attendance.local"))
    def arrive_self(
        authorization: str | None = Header(None),
        body: dict[str, Any] = Body(default_factory=dict),
    ):
        return controller.arrive_self(authorization, body)

    @router.post("/me/exit", openapi_extra=permission_extra("write.attendance.local"))
    def exit_self(
        authorization: str | None = Header(None),
        body: dict[str, Any] = Body(default_factory=dict),
    ):
        return controller.exit_self(authorization, body)

    @router.get("/me", openapi_extra=permission_extra("auth"))
    def list_self(
        authorization: str | None = Header(None),
        date: str | None = Query(None),
    ):
        return controller.list_self(authorization, date)

    return router


def build_coverage_router(controller: AttendanceController) -> APIRouter:
    router = APIRouter(tags=["attendance"])

    @router.get("/coverage", openapi_extra=permission_extra("read.attendance.*"))
    def coverage(
        authorization: str | None = Header(None),
        date: str | None = Query(None),
        subsidiary_id: str | None = Query(None),
    ):
        return controller.coverage(authorization, date, subsidiary_id)

    return router
