from src.application.errors import AuthenticationError, EmployeeNotFoundError
from src.application.incident.list.list_command import ListIncidentsCommand
from src.domain.models.incident import Incident
from src.domain.ports.clock import Clock
from src.domain.ports.employee_repository import EmployeeRepository
from src.domain.ports.incident_repository import IncidentRepository
from src.domain.ports.revoked_token_cache import RevokedTokenCache


class ListIncidentsUseCase:
    def __init__(
        self,
        employees: EmployeeRepository,
        incidents: IncidentRepository,
        revoked_tokens: RevokedTokenCache,
        clock: Clock,
    ) -> None:
        self._employees = employees
        self._incidents = incidents
        self._revoked_tokens = revoked_tokens
        self._clock = clock

    def execute(self, command: ListIncidentsCommand) -> list[Incident]:
        """Return the incidents registered in the caller's subsidiary.

        Raises AuthenticationError when the session is expired or revoked, and
        EmployeeNotFoundError when the caller no longer exists.
        """
        session = command.session
        if session.is_expired(self._clock.now()) or self._revoked_tokens.is_revoked(
            session.token_id
        ):
            raise AuthenticationError("invalid session")

        caller = self._employees.find_by_id(session.employee_id)
        if caller is None:
            raise EmployeeNotFoundError("caller does not exist")

        return self._incidents.list_by_subsidiary(caller.subsidiary_id)
