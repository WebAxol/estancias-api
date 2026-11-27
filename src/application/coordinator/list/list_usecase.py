from src.application.coordinator.list.list_command import ListCoordinatorsCommand
from src.application.errors import SubsidiaryNotFoundError
from src.domain.models.coordinator_summary import CoordinatorSummary
from src.domain.models.paging import PageResult
from src.domain.policies.access_policy import resolve_scope
from src.domain.ports.coordinator_query import CoordinatorQuery
from src.domain.ports.subsidiary_repository import SubsidiaryRepository
class ListCoordinatorsUseCase:
    def __init__(
        self, coordinators: CoordinatorQuery, subsidiaries: SubsidiaryRepository
    ) -> None:
        self._coordinators = coordinators
        self._subsidiaries = subsidiaries
    def execute(self, command: ListCoordinatorsCommand) -> PageResult[CoordinatorSummary]:
        """Return one page of coordinators with their incident counts.
        A Manager sees their own site and a Director every site. Raises
        AccessDeniedError when the caller lacks `read.coordinator.*` (a Coordinator
        or Employee) or asks for another site than their own, and
        SubsidiaryNotFoundError when a requested site does not exist.
        """
        scope = resolve_scope(command.principal, "coordinator", command.subsidiary_id)
        if command.subsidiary_id is not None:
            if self._subsidiaries.find_by_id(command.subsidiary_id) is None:
                raise SubsidiaryNotFoundError("subsidiary does not exist")
        return self._coordinators.list(scope, command.page)
