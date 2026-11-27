from src.application.subsidiary.list.list_command import ListSubsidiariesCommand
from src.domain.models.subsidiary import Subsidiary
from src.domain.policies.access_policy import resolve_scope
from src.domain.ports.subsidiary_repository import SubsidiaryRepository


class ListSubsidiariesUseCase:
    def __init__(self, subsidiaries: SubsidiaryRepository) -> None:
        self._subsidiaries = subsidiaries

    def execute(self, command: ListSubsidiariesCommand) -> list[Subsidiary]:
        """Return the sites inside the caller's scope, without site 0 (requirement 5.1).

        Raises AccessDeniedError without a read.employee permission.
        """
        scope = resolve_scope(command.principal, "employee")
        return self._subsidiaries.list(scope)
