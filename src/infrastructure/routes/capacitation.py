from typing import Any

from fastapi import APIRouter, Body, Header, Query

from src.infrastructure.controllers.capacitation_http import CapacitationController
from src.infrastructure.controllers.http_common import permission_extra


def build_capacitation_router(controller: CapacitationController) -> APIRouter:
    router = APIRouter(prefix="/capacitation", tags=["capacitation"])

    @router.get("", openapi_extra=permission_extra("read.capacitation.*"))
    def list_capacitations(
        authorization: str | None = Header(None),
        subsidiary_id: str | None = Query(None),
    ):
        return controller.list(authorization, subsidiary_id)

    @router.post("", openapi_extra=permission_extra("write.capacitation.*"))
    def create_capacitation(
        authorization: str | None = Header(None),
        body: dict[str, Any] = Body(...),
    ):
        return controller.create(authorization, body)

    @router.post(
        "/assignment", openapi_extra=permission_extra("write.employee_capacitation.local")
    )
    def assign_capacitation(
        authorization: str | None = Header(None),
        body: dict[str, Any] = Body(...),
    ):
        return controller.assign(authorization, body)

    @router.get(
        "/assignment", openapi_extra=permission_extra("read.employee_capacitation.*")
    )
    def list_assignments(
        authorization: str | None = Header(None),
        subsidiary_id: str | None = Query(None),
        capacitation_id: str | None = Query(None),
        employee_id: str | None = Query(None),
        is_pending: str | None = Query(None),
        overdue: str | None = Query(None),
        limit: str | None = Query(None),
        offset: str | None = Query(None),
    ):
        return controller.list_assignments(
            authorization, subsidiary_id, capacitation_id, employee_id,
            is_pending, overdue, limit, offset,
        )

    @router.get("/me", openapi_extra=permission_extra("auth"))
    def list_my_assignments(
        authorization: str | None = Header(None),
        pending: str | None = Query(None),
    ):
        return controller.list_mine(authorization, pending)

    @router.get("/me/{assignment_id}", openapi_extra=permission_extra("auth"))
    def get_my_assignment(assignment_id: str, authorization: str | None = Header(None)):
        return controller.get_mine(authorization, assignment_id)

    @router.post(
        "/me/{assignment_id}/completion", openapi_extra=permission_extra("auth")
    )
    def complete_my_assignment(
        assignment_id: str, authorization: str | None = Header(None)
    ):
        return controller.complete_mine(authorization, assignment_id)

    # Declared last so the literal paths above (and later /me, /assignment) match first.
    @router.get("/{capacitation_id}", openapi_extra=permission_extra("read.capacitation.*"))
    def get_capacitation(capacitation_id: str, authorization: str | None = Header(None)):
        return controller.get(authorization, capacitation_id)

    return router
