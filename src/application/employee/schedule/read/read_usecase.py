from src.application.employee.schedule.read.read_command import ReadMyScheduleCommand
from src.application.errors import EmployeeNotFoundError
from src.domain.models.employee import Schedule
from src.domain.ports.employee_repository import EmployeeRepository
from src.domain.ports.schedule_repository import ScheduleRepository
class ReadMyScheduleUseCase:
    def __init__(self, employees: EmployeeRepository, schedules: ScheduleRepository) -> None:
        self._employees = employees
        self._schedules = schedules
    def execute(self, command: ReadMyScheduleCommand) -> Schedule | None:
        """Return the caller's schedule, or None when none is assigned.
        Needs no permission. Raises EmployeeNotFoundError when the caller no longer exists."""
        caller = self._employees.find_by_id(command.principal.employee_id)
        if caller is None:
            raise EmployeeNotFoundError("caller does not exist")
        if caller.schedule_id is None:
            return None
        return self._schedules.find_by_id(caller.schedule_id)
