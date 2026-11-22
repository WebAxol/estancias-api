from typing import Any

from fastapi import APIRouter, Body, Header

from src.infrastructure.controllers.session_http import SessionController


def build_session_router(controller: SessionController) -> APIRouter:
    router = APIRouter(prefix="/session", tags=["session"])

    @router.post("")
    def login(body: dict[str, Any] = Body(...)):
        return controller.login(body)

    @router.delete("")
    def logout(authorization: str | None = Header(None)):
        return controller.logout(authorization)

    return router
