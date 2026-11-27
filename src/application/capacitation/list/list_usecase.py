from src.application.capacitation.list.list_command import ListCapacitationsCommand
from src.application.errors import SubsidiaryNotFoundError
from src.domain.models.capacitation_view import CapacitationView
from src.domain.policies.access_policy import FOUNDATION_SUBSIDIARY_ID, course_scope
from src.domain.ports.capacitation_repository import CapacitationRepository
from src.domain.ports.subsidiary_repository import SubsidiaryRepository


class ListCapacitationsUseCase:
    def __init__(
        self, capacitations: CapacitationRepository, subsidiaries: SubsidiaryRepository
    ) -> None:
        self._capacitations = capacitations
        self._subsidiaries = subsidiaries

    def execute(self, command: ListCapacitationsCommand) -> list[CapacitationView]:
        """Return the courses inside the caller's scope, with their creator's name.

        A local caller sees their own site plus the Foundation-wide courses. A
        Director sees every site and may narrow by `subsidiary_id`.

        Raises AccessDeniedError without a read.capacitation permission or when
        a local caller asks for another site, and SubsidiaryNotFoundError when
        the requested site does not exist.
        """
        scope = course_scope(command.principal, command.subsidiary_id)
        site = command.subsidiary_id
        if site is not None and site != FOUNDATION_SUBSIDIARY_ID:
            if self._subsidiaries.find_by_id(site) is None:
                raise SubsidiaryNotFoundError("subsidiary does not exist")
        return self._capacitations.list(scope)
