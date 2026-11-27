from src.application.catalog.list.list_command import ListCatalogCommand
from src.domain.models.catalog import CatalogItem, CatalogKind
from src.domain.models.employee import Schedule
from src.domain.ports.catalog_query import CatalogQuery
from src.domain.ports.schedule_repository import ScheduleRepository
class ListCatalogUseCase:
    def __init__(self, catalogs: CatalogQuery, schedules: ScheduleRepository) -> None:
        self._catalogs = catalogs
        self._schedules = schedules
    def execute(self, command: ListCatalogCommand) -> list[CatalogItem] | list[Schedule]:
        """Return the reference list of `command.kind` ordered by id.
        Needs no permission beyond authentication (requirement 4.9)."""
        if command.kind is CatalogKind.SCHEDULES:
            return self._schedules.list_all()
        return self._catalogs.list(command.kind)
