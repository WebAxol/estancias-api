from src.application.errors import SubsidiaryNotFoundError
from src.application.subsidiary.get.get_command import GetSubsidiaryCommand
from src.domain.models.subsidiary import Subsidiary
from src.domain.policies.access_policy import resolve_scope
from src.domain.ports.subsidiary_repository import SubsidiaryRepository
class GetSubsidiaryUseCase:
    def __init__(self, subsidiaries: SubsidiaryRepository) -> None:
        self._subsidiaries = subsidiaries
    def execute(self, command: GetSubsidiaryCommand) -> Subsidiary:
        """Return the caller's own site.
        Raises AccessDeniedError without a read.employee permission, and
        SubsidiaryNotFoundError when the caller has no site (a Director) or the site
        is missing or is site 0.
        """
        principal = command.principal
        resolve_scope(principal, "employee")  # permission check before any lookup
        site_id = principal.subsidiary_id
        if site_id is None or site_id <= 0:
            raise SubsidiaryNotFoundError("caller has no subsidiary")
        site = self._subsidiaries.find_by_id(site_id)
        if site is None:
            raise SubsidiaryNotFoundError("subsidiary does not exist")
        return site
