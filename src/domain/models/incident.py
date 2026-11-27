from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


from src.domain.errors import InvalidIncidentError
from src.domain.models.employee import RecordMetadata


MAX_DESCRIPTION_LENGTH = 500


@dataclass(frozen=True)
class Incident:
    """An incident involving one or more employees (`Incident` and `EmployeeIncident` tables).

    `incident_type_id` references an `IncidentType`. `employee_ids` lists the
    implicated employees: it must not be empty or contain duplicates.
    `metadata` is the audit trail: who registered it and when.
    `occurred_at` is the device time of the event. `subsidiary_id` is the site where
    it happened. Both are None when the database fills them in (the creator's site and
    the insertion time). `client_uuid` is the idempotency key of offline records.
    `id` is None until the incident is persisted.
    """

    incident_type_id: int
    employee_ids: tuple[int, ...]
    metadata: RecordMetadata
    description: str | None = None
    subsidiary_id: int | None = None
    occurred_at: datetime | None = None
    client_uuid: UUID | None = None
    id: int | None = None

    def __post_init__(self) -> None:
        if self.description is not None and len(self.description) > MAX_DESCRIPTION_LENGTH:
            raise InvalidIncidentError(
                f"description must be at most {MAX_DESCRIPTION_LENGTH} characters"
            )
        if not self.employee_ids:
            raise InvalidIncidentError("an incident must involve at least one employee")
        if len(set(self.employee_ids)) != len(self.employee_ids):
            raise InvalidIncidentError("employee_ids must not contain duplicates")
