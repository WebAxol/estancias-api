from dataclasses import dataclass

from src.application.attendance.list.list_command import ListAttendanceCommand
from src.application.errors import (
    AuthenticationError,
    EmployeeNotFoundError,
    ForbiddenError,
)
from src.domain.models.employee import Employee
from src.domain.models.employee_attendance import EmployeeAttendance
from src.domain.ports.attendance_repository import AttendanceRepository
from src.domain.ports.clock import Clock
from src.domain.ports.employee_repository import EmployeeRepository
from src.domain.ports.revoked_token_cache import RevokedTokenCache


@dataclass(frozen=True)
class EmployeeAttendanceSummary:
    """An employee with the entries registered for them today.

    `attendances` is empty when nothing was recorded yet. It may hold more
    than one entry, since an EXITED entry can coexist with another one.
    """

    employee: Employee
    attendances: tuple[EmployeeAttendance, ...]


class ListAttendanceUseCase:
    def __init__(
        self,
        employees: EmployeeRepository,
        attendances: AttendanceRepository,
        revoked_tokens: RevokedTokenCache,
        clock: Clock,
    ) -> None:
        self._employees = employees
        self._attendances = attendances
        self._revoked_tokens = revoked_tokens
        self._clock = clock

    def execute(self, command: ListAttendanceCommand) -> list[EmployeeAttendanceSummary]:
        """Return every employee of the caller's room with today's attendance entries.

        Employees without an entry today are included with an empty
        `attendances`. Raises AuthenticationError when the session is expired
        or revoked, EmployeeNotFoundError when the caller no longer exists, and
        ForbiddenError when the caller has no room.
        """
        session = command.session
        now = self._clock.now()
        if session.is_expired(now) or self._revoked_tokens.is_revoked(session.token_id):
            raise AuthenticationError("invalid session")
        caller = self._employees.find_by_id(session.employee_id)
        if caller is None:
            raise EmployeeNotFoundError("caller does not exist")
        if caller.room_id is None:
            raise ForbiddenError("caller has no room assigned")

        employees = self._employees.list_by_room(caller.room_id)
        entries = self._attendances.list_by_employees_on_day(
            [e.id for e in employees], now.date()
        )
        return [
            EmployeeAttendanceSummary(
                employee=e,
                attendances=tuple(a for a in entries if a.employee_id == e.id),
            )
            for e in employees
        ]
