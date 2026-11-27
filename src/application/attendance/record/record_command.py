from dataclasses import dataclass

from src.application.errors import InvalidCommandError
from src.domain.models.attendance_entry import AttendanceStatus
from src.domain.models.session import Session
from src.domain.policies.attendance_policy import can_record_status


@dataclass(frozen=True)
class AttendanceRecordItem:
    """The status to record for one employee."""

    employee_id: int
    status: AttendanceStatus
    reason: str | None = None


@dataclass(frozen=True)
class RecordAttendanceCommand:
    """Session of the caller, plus the attendance status of each employee.

    `entries` must not be empty, must not repeat an employee, and may only use
    the statuses ON_TIME, LATE and ABSENT.
    """

    session: Session
    entries: tuple[AttendanceRecordItem, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.session, Session):
            raise InvalidCommandError("session is required")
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
            if entry.employee_id in seen:
                raise InvalidCommandError("employee_id must not be repeated")
            seen.add(entry.employee_id)


def _is_id(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0
