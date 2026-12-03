from dataclasses import replace

from src.application.subsidiary.list.list_command import ListSubsidiariesCommand
from src.domain.models.subsidiary import Subsidiary
from src.domain.policies.access_policy import resolve_scope
from src.domain.ports.manager_query import ManagerQueryPort
from src.domain.ports.subsidiary_repository import SubsidiaryRepository


class ListSubsidiariesUseCase:
    def __init__(
        self, subsidiaries: SubsidiaryRepository, managers: ManagerQueryPort
    ) -> None:
        self._subsidiaries = subsidiaries
        self._managers = managers

    def execute(self, command: ListSubsidiariesCommand) -> list[Subsidiary]:
        """Return the sites inside the caller's scope, without site 0 (requirement 5.1),
        each with its manager or None.

        Raises AccessDeniedError without a read.employee permission.
        """
        scope = resolve_scope(command.principal, "employee")
        sites = self._subsidiaries.list(scope)
        if not sites:
            return []
        by_id = self._managers.find_managers([s.id for s in sites])
        return [replace(s, manager=by_id.get(s.id)) for s in sites]
