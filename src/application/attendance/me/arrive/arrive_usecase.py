from dataclasses import dataclass
from datetime import timedelta

from src.application.attendance.me.arrive.arrive_command import ArriveSelfCommand
from src.application.errors import (
    AttendanceAlreadyRecordedError,
    ClientUuidConflictError,
    EmployeeNotFoundError,
    InvalidCommandError,
    SubsidiaryNotFoundError,
)
from src.domain.models.access import Permission
from src.domain.models.attendance_entry import AttendanceEntry, AttendanceStatus
from src.domain.models.employee import DayOfWeek, RecordMetadata
from src.domain.policies.access_policy import require
from src.domain.policies.attendance_policy import arrival_status, blocks_new_record
from src.domain.policies.sync_window import accepts_occurred_at
from src.domain.policies.work_calendar import local_time, work_date
from src.domain.ports.attendance_repository import AttendanceRepository
from src.domain.ports.clock import Clock
from src.domain.ports.employee_repository import EmployeeRepository
from src.domain.ports.schedule_repository import ScheduleRepository
from src.domain.ports.subsidiary_repository import SubsidiaryRepository

_ARRIVALS = (AttendanceStatus.ON_TIME, AttendanceStatus.LATE)
_WEEKDAYS = tuple(DayOfWeek)  # Monday first, like date.weekday()


@dataclass(frozen=True)
class ArrivalResult:
    """The stored arrival. `duplicate` is True when `client_uuid` was already stored.
    `schedule_missing` is True when the status could not be checked against a shift."""

    entry: AttendanceEntry
    schedule_missing: bool
    duplicate: bool


class ArriveSelfUseCase:
    def __init__(
        self,
        employees: EmployeeRepository,
        subsidiaries: SubsidiaryRepository,
        schedules: ScheduleRepository,
        attendances: AttendanceRepository,
        clock: Clock,
        late_grace: timedelta = timedelta(minutes=10),
    ) -> None:
        self._employees = employees
        self._subsidiaries = subsidiaries
        self._schedules = schedules
        self._attendances = attendances
        self._clock = clock
        self._late_grace = late_grace

    def execute(self, command: ArriveSelfCommand) -> ArrivalResult:
        """Register the caller's own arrival. The server computes the status.

        The status is ON_TIME up to the grace period after the shift start of the
        caller's schedule for that weekday (in the site time zone), and LATE after.
        Without a schedule day it is ON_TIME with `schedule_missing`.
        A repeated `client_uuid` returns the stored entry with `duplicate=True`.

        Raises AccessDeniedError without write.attendance.local,
        InvalidCommandError when `occurred_at` is outside the accepted window,
        ClientUuidConflictError when the `client_uuid` belongs to another record,
        AttendanceAlreadyRecordedError when the caller already has an arrival for
        that work date, and EmployeeNotFoundError or SubsidiaryNotFoundError when
        the caller or their site does not exist.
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
            return ArrivalResult(stored, schedule_missing=False, duplicate=True)

        day = work_date(occurred_at, site.timezone)
        existing = self._attendances.list_by_employees_on_day([caller.id], day)
        if blocks_new_record([a.status for a in existing]):
            raise AttendanceAlreadyRecordedError("an arrival is already registered for this day")

        schedule_day = None
        if caller.schedule_id is not None:
            schedule = self._schedules.find_by_id(caller.schedule_id)
            if schedule is not None:
                schedule_day = schedule.for_day(_WEEKDAYS[day.weekday()])
        status, schedule_missing = arrival_status(
            local_time(occurred_at, site.timezone), schedule_day, self._late_grace
        )
        entry = AttendanceEntry(
            employee_id=caller.id,
            status=status,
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
            # A concurrent request stored the same client_uuid first.
            stored = self._stored(command, caller.id)
            if stored is None:
                raise
            return ArrivalResult(stored, schedule_missing=False, duplicate=True)
        return ArrivalResult(saved, schedule_missing=schedule_missing, duplicate=False)

    def _stored(self, command: ArriveSelfCommand, employee_id: int) -> AttendanceEntry | None:
        """The entry stored under the command's client_uuid when it is this caller's arrival."""
        if command.client_uuid is None:
            return None
        found = self._attendances.find_by_client_uuids([command.client_uuid])
        if not found:
            return None
        entry = found[0]
        if entry.employee_id != employee_id or entry.status not in _ARRIVALS:
            raise ClientUuidConflictError("client_uuid belongs to another record")
        return entry
