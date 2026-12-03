from dataclasses import dataclass
from datetime import date

from src.domain.models.access import Scope
from src.domain.models.attendance_entry import AttendanceEntry, AttendanceStatus
from src.domain.models.employee_view import EmployeeView


@dataclass(frozen=True)
class AttendanceView:
    """Read model of one history row: the entry plus the names the audit trail shows."""

    entry: AttendanceEntry
    employee_name: str
    registered_by_name: str


@dataclass(frozen=True)
class AttendanceHistoryFilter:
    """Filters of the attendance history. `date_from` and `date_to` are work dates, both included.

    `scope` limits the sites (by the employee's site) and, for a Coordinator, the
    room (by the room snapshot of each entry). `room_id` narrows further.
    """

    scope: Scope
    date_from: date
    date_to: date
    employee_id: int | None = None
    status: AttendanceStatus | None = None
    room_id: int | None = None


@dataclass(frozen=True)
class EmployeeSheetRow:
    """An active employee with that work date's entries (empty when none)."""

    employee: EmployeeView
    attendances: tuple[AttendanceEntry, ...]
