from src.application.attendance.record.record_command import RecordAttendanceCommand
from src.application.errors import (
    AttendanceAlreadyRecordedError,
    AuthenticationError,
    EmployeeNotFoundError,
    ForbiddenError,
)
from src.domain.models.employee import RecordMetadata
from src.domain.models.attendance_entry import AttendanceEntry
from src.domain.policies.attendance_policy import blocks_new_record
from src.domain.ports.attendance_repository import AttendanceRepository
from src.domain.ports.clock import Clock
from src.domain.ports.employee_repository import EmployeeRepository
from src.domain.ports.revoked_token_cache import RevokedTokenCache


class RecordAttendanceUseCase:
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

    def execute(self, command: RecordAttendanceCommand) -> list[AttendanceEntry]:
        """Record today's attendance for every employee in the command, all or nothing.

        Raises AuthenticationError when the session is expired or revoked,
        EmployeeNotFoundError when the caller or any listed employee does not
        exist, ForbiddenError when the caller has no room or a listed employee
        belongs to another subsidiary or another room than the caller, and
        AttendanceAlreadyRecordedError when a listed employee already has a
        non-EXITED record today. Nothing is saved on failure.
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

        for entry in command.entries:
            employee = self._employees.find_by_id(entry.employee_id)
            if employee is None:
                raise EmployeeNotFoundError(f"employee {entry.employee_id} does not exist")
            if employee.subsidiary_id != caller.subsidiary_id:
                raise ForbiddenError(
                    f"employee {entry.employee_id} belongs to another subsidiary"
                )
            if employee.room_id != caller.room_id:
                raise ForbiddenError(
                    f"employee {entry.employee_id} belongs to another room"
                )

        employee_ids = [entry.employee_id for entry in command.entries]
        existing = self._attendances.list_by_employees_on_day(employee_ids, now.date())
        for employee_id in employee_ids:
            statuses = [a.status for a in existing if a.employee_id == employee_id]
            if blocks_new_record(statuses):
                raise AttendanceAlreadyRecordedError(
                    f"employee {employee_id} already has attendance recorded today"
                )

        metadata = RecordMetadata(
            created_by=caller.id,
            lastly_updated_by=caller.id,
            created_at=now,
            lastly_updated_at=now,
        )
        return self._attendances.save_all(
            [
                AttendanceEntry(
                    employee_id=entry.employee_id,
                    status=entry.status,
                    reason=entry.reason,
                    occurred_at=now,
                    work_date=now.date(),
                    metadata=metadata,
                )
                for entry in command.entries
            ]
        )
