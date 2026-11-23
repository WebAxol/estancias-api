from src.application.capacitation.create.create_command import (
    CreateCapacitationCommand,
)
from src.application.errors import AuthenticationError, EmployeeNotFoundError
from src.domain.models.capacitation import Capacitation
from src.domain.models.employee import RecordMetadata
from src.domain.ports.capacitation_repository import CapacitationRepository
from src.domain.ports.clock import Clock
from src.domain.ports.employee_repository import EmployeeRepository
from src.domain.ports.revoked_token_cache import RevokedTokenCache


class CreateCapacitationUseCase:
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

    def execute(self, command: CreateCapacitationCommand) -> Capacitation:
        """Create a capacitation and return it with its generated id.

        Raises AuthenticationError when the session is expired or revoked and
        EmployeeNotFoundError when the caller no longer exists.
        """
        session = command.session
        now = self._clock.now()
        if session.is_expired(now) or self._revoked_tokens.is_revoked(session.token_id):
            raise AuthenticationError("invalid session")
        caller = self._employees.find_by_id(session.employee_id)
        if caller is None:
            raise EmployeeNotFoundError("caller does not exist")
        metadata = RecordMetadata(
            created_by=caller.id,
            lastly_updated_by=caller.id,
            created_at=now,
            lastly_updated_at=now,
        )
        return self._capacitations.save(
            Capacitation(
                name=command.name,
                description=command.description,
                metadata=metadata,
            )
        )
