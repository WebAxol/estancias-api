from dataclasses import replace

from src.application.errors import SubsidiaryNotFoundError
from src.application.subsidiary.get.get_command import GetSubsidiaryCommand
from src.domain.models.subsidiary import Subsidiary
from src.domain.ports.manager_query import ManagerQueryPort
from src.domain.ports.subsidiary_repository import SubsidiaryRepository


class GetSubsidiaryUseCase:
    def __init__(
        self, subsidiaries: SubsidiaryRepository, managers: ManagerQueryPort
    ) -> None:
        self._subsidiaries = subsidiaries
        self._managers = managers

    def execute(self, command: GetSubsidiaryCommand) -> Subsidiary:
        """Return the caller's own site.
        Any authenticated caller may read their own site, so no permission is needed.
        Raises SubsidiaryNotFoundError when the caller has no site (a Director) or the
        site is missing or is site 0.
        """
        principal = command.principal
        site_id = principal.subsidiary_id
        if site_id is None or site_id <= 0:
            raise SubsidiaryNotFoundError("caller has no subsidiary")
        site = self._subsidiaries.find_by_id(site_id)
        if site is None:
            raise SubsidiaryNotFoundError("subsidiary does not exist")
        manager = self._managers.find_managers([site.id]).get(site.id)
        return replace(site, manager=manager)
