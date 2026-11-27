from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum

from uuid import UUID

from src.domain.errors import InvalidAttendanceError
from src.domain.models.employee import RecordMetadata


class AttendanceStatus(Enum):
    """Values match the `assistance_status` enum in the database."""

    ON_TIME = "ON_TIME"
    LATE = "LATE"
    EXITED = "EXITED"
    ABSENT = "ABSENT"


MAX_REASON_LENGTH = 255


@dataclass(frozen=True)
class AttendanceEntry:
    """One attendance entry for an employee.

    `occurred_at` is the device time of the event and `work_date` its calendar
    day in the site's time zone. `metadata` is the audit trail: who registered
    the entry and when. `room_id` and `schedule_id` are None when the database
    trigger takes the snapshot. `id` is None until the entry is persisted.
    """

    employee_id: int
    status: AttendanceStatus
    occurred_at: datetime
    work_date: date
    metadata: RecordMetadata
    room_id: int | None = None
    schedule_id: int | None = None
    reason: str | None = None
    client_uuid: UUID | None = None
    id: int | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.status, AttendanceStatus):
            raise InvalidAttendanceError("status is not a valid attendance status")
        if self.status is AttendanceStatus.ABSENT and not (self.reason or "").strip():
            raise InvalidAttendanceError("reason is required when status is ABSENT")
        if self.reason is not None and len(self.reason) > MAX_REASON_LENGTH:
            raise InvalidAttendanceError(
                f"reason must be at most {MAX_REASON_LENGTH} characters"
            )

    @property
    def registered_by(self) -> int:
        return self.metadata.created_by

    @property
    def registered_at(self):
        return self.metadata.created_at
