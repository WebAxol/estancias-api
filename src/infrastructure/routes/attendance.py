from typing import Any

from fastapi import APIRouter, Body, Header

from src.infrastructure.controllers.attendance_http import AttendanceController


def build_attendance_router(controller: AttendanceController) -> APIRouter:
    router = APIRouter(prefix="/attendance", tags=["attendance"])

    @router.get("")
    def list_attendance(
        authorization: str | None = Header(None)
    ):
        return controller.list(authorization)

    @router.post("")
    def record_attendance(
        authorization: str | None = Header(None),
        body: dict[str, Any] = Body(...),
    ):
        return controller.record(authorization, body)

    return router
