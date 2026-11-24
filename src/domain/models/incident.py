from dataclasses import dataclass

from src.domain.errors import InvalidIncidentError
from src.domain.models.employee import RecordMetadata


@dataclass(frozen=True)
class Incident:
    """An incident involving one or more employees (`Incident` and `EmployeeIncident` tables).

    `incident_type_id` references an `IncidentType`. `employee_ids` lists the
    implicated employees: it must not be empty or contain duplicates.
    `metadata` is the audit trail: who registered it and when.
    `id` is None until the incident is persisted.
    """

    incident_type_id: int
    employee_ids: tuple[int, ...]
    metadata: RecordMetadata
    id: int | None = None

    def __post_init__(self) -> None:
        if not self.employee_ids:
            raise InvalidIncidentError("an incident must involve at least one employee")
        if len(set(self.employee_ids)) != len(self.employee_ids):
            raise InvalidIncidentError("employee_ids must not contain duplicates")
