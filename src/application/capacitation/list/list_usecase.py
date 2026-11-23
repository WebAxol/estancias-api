from dataclasses import dataclass

from src.application.capacitation.list.list_command import ListCapacitationsCommand
from src.application.errors import AuthenticationError
from src.domain.models.capacitation import Capacitation
from src.domain.ports.capacitation_repository import CapacitationRepository
from src.domain.ports.clock import Clock
from src.domain.ports.employee_repository import EmployeeRepository
from src.domain.ports.revoked_token_cache import RevokedTokenCache


@dataclass(frozen=True)
class CapacitationSummary:
    """A capacitation with the name of the employee who created it.

    `created_by_name` is None when the creator no longer exists. The creation
    date is `capacitation.metadata.created_at`.
    """

    capacitation: Capacitation
    created_by_name: str | None


class ListCapacitationsUseCase:
    def __init__(
        self,
        employees: EmployeeRepository,
        capacitations: CapacitationRepository,
        revoked_tokens: RevokedTokenCache,
        clock: Clock,
    ) -> None:
        self._employees = employees
        self._capacitations = capacitations
        self._revoked_tokens = revoked_tokens
        self._clock = clock

    def execute(self, command: ListCapacitationsCommand) -> list[CapacitationSummary]:
        """Return every capacitation registered globally, with its creator's name.

        Raises AuthenticationError when the session is expired or revoked.
        """
        session = command.session
        if session.is_expired(self._clock.now()) or self._revoked_tokens.is_revoked(
            session.token_id
        ):
            raise AuthenticationError("invalid session")

        names: dict[int, str | None] = {}
        summaries = []
        for capacitation in self._capacitations.list_all():
            author_id = capacitation.metadata.created_by
            if author_id not in names:
                author = self._employees.find_by_id(author_id)
                names[author_id] = author.name if author else None
            summaries.append(CapacitationSummary(capacitation, names[author_id]))
        return summaries
