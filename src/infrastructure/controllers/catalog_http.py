from typing import Any
from fastapi.responses import JSONResponse
from src.application.catalog.list.list_command import ListCatalogCommand
from src.application.catalog.list.list_usecase import ListCatalogUseCase
from src.application.session.authenticate.authenticate_usecase import AuthenticateUseCase
from src.domain.models.catalog import CatalogItem, CatalogKind
from src.domain.models.employee import Schedule
from src.infrastructure.controllers.http_common import authenticate, respond, success
def schedule_to_dict(schedule: Schedule) -> dict[str, Any]:
    return {
        "id": schedule.id,
        "name": schedule.name,
        "days": [
            {
                "day": d.day.value,
                "entry_time": d.entry_time.isoformat(),
                "exit_time": d.exit_time.isoformat(),
            }
            for d in schedule.days
        ],
    }
def _item_to_dict(item: CatalogItem) -> dict[str, Any]:
    return {"id": item.id, "name": item.name, "description": item.description}
class CatalogController:
    def __init__(self, list_catalog: ListCatalogUseCase, authenticator: AuthenticateUseCase) -> None:
        self._list_catalog = list_catalog
        self._authenticator = authenticator
    def list(self, authorization: str | None, kind: CatalogKind, key: str) -> JSONResponse:
        def action() -> JSONResponse:
            principal = authenticate(self._authenticator, authorization)
            items = self._list_catalog.execute(ListCatalogCommand(principal, kind))
            convert = schedule_to_dict if kind is CatalogKind.SCHEDULES else _item_to_dict
            return success(f"{key} listed", {key: [convert(i) for i in items]})
        return respond(action)
