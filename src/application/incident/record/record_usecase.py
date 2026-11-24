from src.application.errors import (
    AuthenticationError,
    EmployeeNotFoundError,
    ForbiddenError,
    IncidentTypeNotFoundError,
)
from src.application.incident.record.record_command import RecordIncidentCommand
from src.domain.models.employee import RecordMetadata
from src.domain.models.incident import Incident
from src.domain.ports.clock import Clock
from src.domain.ports.employee_repository import EmployeeRepository
from src.domain.ports.incident_repository import IncidentRepository
from src.domain.ports.incident_type_repository import IncidentTypeRepository
from src.domain.ports.revoked_token_cache import RevokedTokenCache


class RecordIncidentUseCase:
    def __init__(
        self,
        employees: EmployeeRepository,
        incident_types: IncidentTypeRepository,
        incidents: IncidentRepository,
        revoked_tokens: RevokedTokenCache,
        clock: Clock,
    ) -> None:
        self._employees = employees
        self._incident_types = incident_types
        self._incidents = incidents
        self._revoked_tokens = revoked_tokens
        self._clock = clock

    def execute(self, command: RecordIncidentCommand) -> Incident:
        """Register an incident and return it with its generated id.

        Raises AuthenticationError when the session is expired or revoked,
        EmployeeNotFoundError when the caller or an implicated employee does
        not exist, ForbiddenError when an implicated employee belongs to
        another subsidiary than the caller, and IncidentTypeNotFoundError when
        the incident type does not exist. Nothing is saved on failure.
        """
        session = command.session
        now = self._clock.now()
        if session.is_expired(now) or self._revoked_tokens.is_revoked(session.token_id):
            raise AuthenticationError("invalid session")

        caller = self._employees.find_by_id(session.employee_id)
        if caller is None:
            raise EmployeeNotFoundError("caller does not exist")

        if self._incident_types.find_by_id(command.incident_type_id) is None:
            raise IncidentTypeNotFoundError(
                f"incident type {command.incident_type_id} does not exist"
            )

        for employee_id in command.employee_ids:
            employee = self._employees.find_by_id(employee_id)
            if employee is None:
                raise EmployeeNotFoundError(f"employee {employee_id} does not exist")
            if employee.subsidiary_id != caller.subsidiary_id:
                raise ForbiddenError(
                    f"employee {employee_id} belongs to another subsidiary"
                )

        metadata = RecordMetadata(
            created_by=caller.id,
            lastly_updated_by=caller.id,
            created_at=now,
            lastly_updated_at=now,
        )
        return self._incidents.save(
            Incident(
                incident_type_id=command.incident_type_id,
                employee_ids=tuple(command.employee_ids),
                metadata=metadata,
            )
        )
