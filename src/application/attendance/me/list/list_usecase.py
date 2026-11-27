from src.application.attendance.me.list.list_command import ListMyAttendanceCommand
from src.application.errors import EmployeeNotFoundError, SubsidiaryNotFoundError
from src.domain.models.attendance_entry import AttendanceEntry
from src.domain.policies.work_calendar import today
from src.domain.ports.attendance_repository import AttendanceRepository
from src.domain.ports.clock import Clock
from src.domain.ports.employee_repository import EmployeeRepository
from src.domain.ports.subsidiary_repository import SubsidiaryRepository


class ListMyAttendanceUseCase:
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

    def execute(self, command: ListMyAttendanceCommand) -> list[AttendanceEntry]:
        """Return the caller's entries for the work date, ordered by id.

        The default date is today in the caller's site time zone. Needs no
        permission, since it only reads the caller's own data. Raises
        EmployeeNotFoundError or SubsidiaryNotFoundError when the caller or their
        site no longer exists.
        """
        caller = self._employees.find_by_id(command.principal.employee_id)
        if caller is None:
            raise EmployeeNotFoundError("caller does not exist")
        day = command.date
        if day is None:
            site = self._subsidiaries.find_by_id(caller.subsidiary_id)
            if site is None:
                raise SubsidiaryNotFoundError("subsidiary does not exist")
            day = today(self._clock.now(), site.timezone)
        return self._attendances.list_by_employees_on_day([caller.id], day)
