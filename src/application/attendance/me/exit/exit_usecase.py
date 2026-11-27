from dataclasses import dataclass

from src.application.attendance.me.exit.exit_command import ExitSelfCommand
from src.application.errors import (
    AttendanceAlreadyRecordedError,
    ClientUuidConflictError,
    EmployeeNotFoundError,
    InvalidCommandError,
    NoArrivalError,
    SubsidiaryNotFoundError,
)
from src.domain.models.access import Permission
from src.domain.models.attendance_entry import AttendanceEntry, AttendanceStatus
from src.domain.models.employee import RecordMetadata
from src.domain.policies.access_policy import require
from src.domain.policies.attendance_policy import can_exit
from src.domain.policies.sync_window import accepts_occurred_at
from src.domain.policies.work_calendar import work_date
from src.domain.ports.attendance_repository import AttendanceRepository
from src.domain.ports.clock import Clock
from src.domain.ports.employee_repository import EmployeeRepository
from src.domain.ports.subsidiary_repository import SubsidiaryRepository


@dataclass(frozen=True)
class ExitResult:
    """The stored exit. `duplicate` is True when `client_uuid` was already stored."""

    entry: AttendanceEntry
    duplicate: bool


class ExitSelfUseCase:
    def __init__(
        self,
        employees: EmployeeRepository,
        subsidiaries: SubsidiaryRepository,
        attendances: AttendanceRepository,
        clock: Clock,
    ) -> None:
        self._employees = employees
        self._subsidiaries = subsidiaries
        self._attendances = attendances
        self._clock = clock

    def execute(self, command: ExitSelfCommand) -> ExitResult:
        """Register the caller's own exit (an EXITED entry) for the work date.

        A repeated `client_uuid` returns the stored entry with `duplicate=True`.

        Raises AccessDeniedError without write.attendance.local,
        InvalidCommandError when `occurred_at` is outside the accepted window,
        ClientUuidConflictError when the `client_uuid` belongs to another record,
        NoArrivalError when the caller has no arrival (ON_TIME or LATE) that day,
        AttendanceAlreadyRecordedError when an exit already exists, and
        EmployeeNotFoundError or SubsidiaryNotFoundError when the caller or their
        site does not exist.
        """
        require(command.principal, Permission.WRITE_ATTENDANCE_LOCAL)
        caller = self._employees.find_by_id(command.principal.employee_id)
        if caller is None:
            raise EmployeeNotFoundError("caller does not exist")
        site = self._subsidiaries.find_by_id(caller.subsidiary_id)
        if site is None:
            raise SubsidiaryNotFoundError("subsidiary does not exist")
        now = self._clock.now()
        occurred_at = command.occurred_at or now
        if not accepts_occurred_at(occurred_at, now):
            raise InvalidCommandError("occurred_at is outside the accepted window")

        stored = self._stored(command, caller.id)
        if stored is not None:
            return ExitResult(stored, duplicate=True)

        day = work_date(occurred_at, site.timezone)
        statuses = [
            a.status for a in self._attendances.list_by_employees_on_day([caller.id], day)
        ]
        if AttendanceStatus.EXITED in statuses:
            raise AttendanceAlreadyRecordedError("an exit is already registered for this day")
        if not can_exit(statuses):
            raise NoArrivalError("no arrival is registered for this day")

        entry = AttendanceEntry(
            employee_id=caller.id,
            status=AttendanceStatus.EXITED,
            occurred_at=occurred_at,
            work_date=day,
            client_uuid=command.client_uuid,
            metadata=RecordMetadata(
                created_by=caller.id,
                lastly_updated_by=caller.id,
                created_at=now,
                lastly_updated_at=now,
            ),
        )
        try:
            saved = self._attendances.save_all([entry])[0]
        except ClientUuidConflictError:
            stored = self._stored(command, caller.id)
            if stored is None:
                raise
            return ExitResult(stored, duplicate=True)
        return ExitResult(saved, duplicate=False)

    def _stored(self, command: ExitSelfCommand, employee_id: int) -> AttendanceEntry | None:
        """The entry stored under the command's client_uuid when it is this caller's exit."""
        if command.client_uuid is None:
            return None
        found = self._attendances.find_by_client_uuids([command.client_uuid])
        if not found:
            return None
        entry = found[0]
        if entry.employee_id != employee_id or entry.status is not AttendanceStatus.EXITED:
            raise ClientUuidConflictError("client_uuid belongs to another record")
        return entry
