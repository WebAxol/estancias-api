from collections import defaultdict

from src.application.attendance.batch_result import BatchResult
from src.application.attendance.exit.exit_command import ExitAttendanceCommand
from src.application.errors import (
    AttendanceAlreadyRecordedError,
    ClientUuidConflictError,
    EmployeeNotFoundError,
    InvalidCommandError,
    NoArrivalError,
    SubsidiaryNotFoundError,
)
from src.domain.models.attendance_entry import AttendanceEntry, AttendanceStatus
from src.domain.models.employee import RecordMetadata
from src.domain.policies.access_policy import (
    require_attendance_target,
    require_group_attendance,
)
from src.domain.policies.attendance_policy import can_exit
from src.domain.policies.sync_window import accepts_occurred_at
from src.domain.policies.work_calendar import work_date
from src.domain.ports.attendance_repository import AttendanceRepository
from src.domain.ports.clock import Clock
from src.domain.ports.employee_repository import EmployeeRepository
from src.domain.ports.subsidiary_repository import SubsidiaryRepository


class ExitAttendanceUseCase:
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

    def execute(self, command: ExitAttendanceCommand) -> BatchResult:
        """Record an EXITED entry for each employee, all or nothing.

        Same scope as the group record: a Coordinator reaches their own room and
        a Manager their own site. An item whose `client_uuid` is already stored
        is returned as a duplicate.
        Raises AccessDeniedError when the caller is not a Coordinator or Manager
        with write.attendance.local, or a target is outside their scope,
        EmployeeNotFoundError when a listed employee does not exist,
        InvalidCommandError when `occurred_at` is outside the accepted window,
        ClientUuidConflictError when a `client_uuid` belongs to another record,
        NoArrivalError when an employee has no arrival (ON_TIME or LATE) that
        day, and AttendanceAlreadyRecordedError when an exit already exists.
        Nothing is saved on failure.
        """
        principal = command.principal
        require_group_attendance(principal)
        ids = [item.employee_id for item in command.items]
        found = {e.id: e for e in self._employees.list_by_ids(ids)}
        for employee_id in ids:
            if employee_id not in found:
                raise EmployeeNotFoundError(f"employee {employee_id} does not exist")
        for target in found.values():
            require_attendance_target(principal, target)
        site = self._subsidiaries.find_by_id(principal.subsidiary_id)
        if site is None:
            raise SubsidiaryNotFoundError("subsidiary does not exist")

        now = self._clock.now()
        occurred_at = command.occurred_at or now
        if not accepts_occurred_at(occurred_at, now):
            raise InvalidCommandError("occurred_at is outside the accepted window")
        day = work_date(occurred_at, site.timezone)

        uuids = [item.client_uuid for item in command.items if item.client_uuid]
        stored = {e.client_uuid: e for e in self._attendances.find_by_client_uuids(uuids)}
        for item in command.items:
            entry = stored.get(item.client_uuid) if item.client_uuid else None
            if entry is not None and (
                entry.employee_id != item.employee_id
                or entry.status is not AttendanceStatus.EXITED
            ):
                raise ClientUuidConflictError("client_uuid belongs to another record")

        fresh = [i for i in command.items if i.client_uuid is None or i.client_uuid not in stored]
        statuses: dict[int, list[AttendanceStatus]] = defaultdict(list)
        if fresh:
            for a in self._attendances.list_by_employees_on_day(
                [i.employee_id for i in fresh], day
            ):
                statuses[a.employee_id].append(a.status)
        for item in fresh:
            current = statuses[item.employee_id]
            if AttendanceStatus.EXITED in current:
                raise AttendanceAlreadyRecordedError(
                    f"employee {item.employee_id} already has an exit for {day}"
                )
            if not can_exit(current):
                raise NoArrivalError(f"employee {item.employee_id} has no arrival for {day}")

        metadata = RecordMetadata(
            created_by=principal.employee_id,
            lastly_updated_by=principal.employee_id,
            created_at=now,
            lastly_updated_at=now,
        )
        new_entries = [
            AttendanceEntry(
                employee_id=item.employee_id,
                status=AttendanceStatus.EXITED,
                occurred_at=occurred_at,
                work_date=day,
                client_uuid=item.client_uuid,
                metadata=metadata,
            )
            for item in fresh
        ]
        saved = iter(self._attendances.save_all(new_entries) if new_entries else [])
        entries = []
        duplicates = set()
        for item in command.items:
            if item.client_uuid is not None and item.client_uuid in stored:
                entries.append(stored[item.client_uuid])
                duplicates.add(item.employee_id)
            else:
                entries.append(next(saved))
        return BatchResult(tuple(entries), frozenset(duplicates))
