from dataclasses import dataclass
from enum import Enum

from src.domain.errors import InvalidAttendanceError
from src.domain.models.employee import RecordMetadata


class AttendanceStatus(Enum):
    """Values match the `assistance_status` enum in the database."""

    ON_TIME = "ON_TIME"
    LATE = "LATE"
    EXITED = "EXITED"
    ABSENT = "ABSENT"


@dataclass(frozen=True)
class EmployeeAttendance:
    """One attendance entry for an employee.

    `metadata` is the audit trail: who registered the entry and when.
    `id` is None until the entry is persisted.
    """

    employee_id: int
    status: AttendanceStatus
    metadata: RecordMetadata
    id: int | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.status, AttendanceStatus):
            raise InvalidAttendanceError("status is not a valid attendance status")

    @property
    def registered_by(self) -> int:
        return self.metadata.created_by

    @property
    def registered_at(self):
        return self.metadata.created_at
