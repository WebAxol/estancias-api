from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from src.application.errors import InvalidCommandError
from src.domain.models.attendance_entry import MAX_REASON_LENGTH, AttendanceStatus
from src.domain.models.principal import Principal
from src.domain.policies.attendance_policy import can_record_status


@dataclass(frozen=True)
class AttendanceRecordItem:
    """The status to record for one employee.

    `occurred_at` (timezone-aware) defaults to the server time. `client_uuid`
    makes the item idempotent.
    """

    employee_id: int
    status: AttendanceStatus
    reason: str | None = None
    occurred_at: datetime | None = None
    client_uuid: UUID | None = None


@dataclass(frozen=True)
class RecordAttendanceCommand:
    """Principal of the caller, plus the attendance status of each employee.

    `entries` must not be empty, must not repeat an employee, and may only use
    the statuses ON_TIME, LATE and ABSENT. ABSENT needs a non-blank `reason`;
    any `reason` has at most 255 characters.
    """

    principal: Principal
    entries: tuple[AttendanceRecordItem, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.principal, Principal):
            raise InvalidCommandError("principal is required")
        if not isinstance(self.entries, tuple) or not self.entries:
            raise InvalidCommandError("entries must not be empty")
        seen: set[int] = set()
        for entry in self.entries:
            if not isinstance(entry, AttendanceRecordItem):
                raise InvalidCommandError("entries must contain attendance entries")
            if not _is_id(entry.employee_id):
                raise InvalidCommandError("employee_id must be a positive integer")
            if not isinstance(entry.status, AttendanceStatus) or not can_record_status(
                entry.status
            ):
                raise InvalidCommandError("status must be ON_TIME, LATE or ABSENT")
            _check_reason(entry)
            if entry.occurred_at is not None and (
                not isinstance(entry.occurred_at, datetime)
                or entry.occurred_at.tzinfo is None
            ):
                raise InvalidCommandError("occurred_at must be a datetime with time zone")
            if entry.client_uuid is not None and not isinstance(entry.client_uuid, UUID):
                raise InvalidCommandError("client_uuid must be a UUID")
            if entry.employee_id in seen:
                raise InvalidCommandError("employee_id must not be repeated")
            seen.add(entry.employee_id)


def _check_reason(entry: AttendanceRecordItem) -> None:
    if entry.reason is not None and not isinstance(entry.reason, str):
        raise InvalidCommandError("reason must be a string")
    if entry.status is AttendanceStatus.ABSENT and not (entry.reason or "").strip():
        raise InvalidCommandError("reason is required when status is ABSENT")
    if entry.reason is not None and len(entry.reason) > MAX_REASON_LENGTH:
        raise InvalidCommandError(
            f"reason must be at most {MAX_REASON_LENGTH} characters"
        )


def _is_id(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0
