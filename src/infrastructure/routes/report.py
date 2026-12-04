from fastapi import APIRouter, Header, Query

from src.infrastructure.controllers.http_common import permission_extra
from src.infrastructure.controllers.report_http import ReportController


def build_report_router(controller: ReportController) -> APIRouter:
    router = APIRouter(prefix="/report", tags=["report"])

    @router.get("", openapi_extra=permission_extra("read.report.*"))
    def general_report(
        authorization: str | None = Header(None),
        date_from: str | None = Query(None, alias="from"),
        date_to: str | None = Query(None, alias="to"),
        subsidiary_id: str | None = Query(None),
    ):
        return controller.general(authorization, date_from, date_to, subsidiary_id)
    @router.get("/{kind}", openapi_extra=permission_extra("read.report.*"))
    def report(
        kind: str,
        authorization: str | None = Header(None),
        output_format: str | None = Query(None, alias="format"),
        date_from: str | None = Query(None, alias="from"),
        date_to: str | None = Query(None, alias="to"),
        subsidiary_id: str | None = Query(None),
    ):
        return controller.report(
            authorization, kind, output_format, date_from, date_to, subsidiary_id
        )

    return router
