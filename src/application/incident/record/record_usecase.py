from dataclasses import dataclass

from src.application.errors import (
    ClientUuidConflictError,
    EmployeeNotFoundError,
    IncidentTypeNotFoundError,
    InvalidCommandError,
)
from src.application.incident.record.record_command import RecordIncidentCommand
from src.domain.models.access import Permission
from src.domain.models.employee import RecordMetadata
from src.domain.models.incident import Incident
from src.domain.policies.access_policy import require, require_site
from src.domain.policies.sync_window import accepts_occurred_at
from src.domain.ports.clock import Clock
from src.domain.ports.employee_repository import EmployeeRepository
from src.domain.ports.incident_repository import IncidentRepository
from src.domain.ports.incident_type_repository import IncidentTypeRepository


@dataclass(frozen=True)
class IncidentResult:
    """The stored incident. `duplicate` is True when `client_uuid` was already stored."""

    incident: Incident
    duplicate: bool


class RecordIncidentUseCase:
    def __init__(
        self,
        employees: EmployeeRepository,
        incident_types: IncidentTypeRepository,
        incidents: IncidentRepository,
        clock: Clock,
    ) -> None:
        self._employees = employees
        self._incident_types = incident_types
        self._incidents = incidents
        self._clock = clock

    def execute(self, command: RecordIncidentCommand) -> IncidentResult:
        """Register an incident and return it with its generated id.

        Every implicated employee must belong to the caller's site. A repeated
        `client_uuid` of the same caller returns the stored incident with
        `duplicate=True` and saves nothing.

        Raises AccessDeniedError without write.incident.local or when an
        employee belongs to another site, EmployeeNotFoundError when an
        employee does not exist, IncidentTypeNotFoundError when the type does
        not exist, InvalidCommandError when `occurred_at` is outside the
        accepted window, and ClientUuidConflictError when the `client_uuid`
        belongs to an incident of another caller. Nothing is saved on failure.
        """
        principal = command.principal
        require(principal, Permission.WRITE_INCIDENT_LOCAL)
        stored = self._stored(command)
        if stored is not None:
            return IncidentResult(stored, duplicate=True)
        if self._incident_types.find_by_id(command.incident_type_id) is None:
            raise IncidentTypeNotFoundError(
                f"incident type {command.incident_type_id} does not exist"
            )
        ids = list(command.employee_ids)
        found = {e.id: e for e in self._employees.list_by_ids(ids)}
        for employee_id in ids:
            if employee_id not in found:
                raise EmployeeNotFoundError(f"employee {employee_id} does not exist")
        for employee in found.values():
            require_site(principal, "incident", "write", employee.subsidiary_id)
        now = self._clock.now()
        occurred_at = command.occurred_at or now
        if not accepts_occurred_at(occurred_at, now):
            raise InvalidCommandError("occurred_at is outside the accepted window")
        incident = Incident(
            incident_type_id=command.incident_type_id,
            employee_ids=tuple(ids),
            description=command.description,
            subsidiary_id=principal.subsidiary_id,
            occurred_at=occurred_at,
            client_uuid=command.client_uuid,
            metadata=RecordMetadata(
                created_by=principal.employee_id,
                lastly_updated_by=principal.employee_id,
                created_at=now,
                lastly_updated_at=now,
            ),
        )
        try:
            return IncidentResult(self._incidents.save(incident), duplicate=False)
        except ClientUuidConflictError:
            # A concurrent request stored the same client_uuid first.
            stored = self._stored(command)
            if stored is None:
                raise
            return IncidentResult(stored, duplicate=True)

    def _stored(self, command: RecordIncidentCommand) -> Incident | None:
        """The incident stored under the command's client_uuid, when it is this caller's."""
        if command.client_uuid is None:
            return None
        found = self._incidents.find_by_client_uuid(command.client_uuid)
        if found is None:
            return None
        if found.metadata.created_by != command.principal.employee_id:
            raise ClientUuidConflictError("client_uuid belongs to another record")
        return found
