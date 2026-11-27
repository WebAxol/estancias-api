from collections import defaultdict
from datetime import date

from src.application.attendance.batch_result import BatchResult
from src.application.attendance.record.record_command import RecordAttendanceCommand
from src.application.errors import (
    AttendanceAlreadyRecordedError,
    ClientUuidConflictError,
    EmployeeNotFoundError,
    InvalidCommandError,
    SubsidiaryNotFoundError,
)
from src.domain.models.attendance_entry import AttendanceEntry, AttendanceStatus
from src.domain.models.employee import RecordMetadata
from src.domain.policies.access_policy import (
    require_attendance_target,
    require_group_attendance,
)
from src.domain.policies.attendance_policy import blocks_new_record
from src.domain.policies.sync_window import accepts_occurred_at
from src.domain.policies.work_calendar import work_date
from src.domain.ports.attendance_repository import AttendanceRepository
from src.domain.ports.clock import Clock
from src.domain.ports.employee_repository import EmployeeRepository
from src.domain.ports.subsidiary_repository import SubsidiaryRepository

_ARRIVAL_KIND = (AttendanceStatus.ON_TIME, AttendanceStatus.LATE, AttendanceStatus.ABSENT)


class RecordAttendanceUseCase:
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

    def execute(self, command: RecordAttendanceCommand) -> BatchResult:
        """Record the attendance of several employees, all or nothing.

        A Coordinator may record employees of their own room and a Manager
        employees of their own site. Entries come back in request order. An item
        whose `client_uuid` is already stored is returned as a duplicate and not
        saved again.
        Raises AccessDeniedError when the caller is not a Coordinator or Manager
        with write.attendance.local, or a target is outside their scope,
        EmployeeNotFoundError when a listed employee does not exist,
        InvalidCommandError when an `occurred_at` is outside the accepted window,
        ClientUuidConflictError when a `client_uuid` belongs to another record,
        and AttendanceAlreadyRecordedError when an employee already has an
        arrival (ON_TIME, LATE or ABSENT) for the work date. Nothing is saved
        on failure.
        """
        principal = command.principal
        require_group_attendance(principal)
        ids = [item.employee_id for item in command.entries]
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
        planned = []
        for item in command.entries:
            occurred_at = item.occurred_at or now
            if not accepts_occurred_at(occurred_at, now):
                raise InvalidCommandError("occurred_at is outside the accepted window")
            planned.append((item, occurred_at, work_date(occurred_at, site.timezone)))

        uuids = [item.client_uuid for item in command.entries if item.client_uuid]
        stored = {e.client_uuid: e for e in self._attendances.find_by_client_uuids(uuids)}
        for item in command.entries:
            entry = stored.get(item.client_uuid) if item.client_uuid else None
            if entry is not None and (
                entry.employee_id != item.employee_id or entry.status not in _ARRIVAL_KIND
            ):
                raise ClientUuidConflictError("client_uuid belongs to another record")

        fresh = [p for p in planned if p[0].client_uuid not in stored or p[0].client_uuid is None]
        by_day: dict[date, list[int]] = defaultdict(list)
        for item, _, day in fresh:
            by_day[day].append(item.employee_id)
        for day, day_ids in by_day.items():
            statuses: dict[int, list[AttendanceStatus]] = defaultdict(list)
            for a in self._attendances.list_by_employees_on_day(day_ids, day):
                statuses[a.employee_id].append(a.status)
            for employee_id in day_ids:
                if blocks_new_record(statuses[employee_id]):
                    raise AttendanceAlreadyRecordedError(
                        f"employee {employee_id} already has attendance recorded for {day}"
                    )

        metadata = RecordMetadata(
            created_by=principal.employee_id,
            lastly_updated_by=principal.employee_id,
            created_at=now,
            lastly_updated_at=now,
        )
        new_entries = [
            AttendanceEntry(
                employee_id=item.employee_id,
                status=item.status,
                reason=item.reason,
                occurred_at=occurred_at,
                work_date=day,
                client_uuid=item.client_uuid,
                metadata=metadata,
            )
            for item, occurred_at, day in fresh
        ]
        saved = iter(self._attendances.save_all(new_entries) if new_entries else [])
        entries = []
        duplicates = set()
        for item, _, _ in planned:
            if item.client_uuid is not None and item.client_uuid in stored:
                entries.append(stored[item.client_uuid])
                duplicates.add(item.employee_id)
            else:
                entries.append(next(saved))
        return BatchResult(tuple(entries), frozenset(duplicates))
