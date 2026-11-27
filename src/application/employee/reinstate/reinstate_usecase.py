from src.application.employee.reinstate.reinstate_command import (
    ReinstateEmployeeCommand,
)
from src.application.errors import EmployeeNotFoundError
from src.domain.models.employee_view import EmployeeView
from src.domain.policies.access_policy import require_manageable, resolve_scope
from src.domain.ports.employee_repository import EmployeeRepository


class ReinstateEmployeeUseCase:
    def __init__(self, employees: EmployeeRepository) -> None:
        self._employees = employees

    def execute(self, command: ReinstateEmployeeCommand) -> EmployeeView:
        """Reinstate a terminated employee (requirement 1.4, 4, 13.3).

        Raises AccessDeniedError when the caller has no write.employee permission or
        cannot manage the target (Manager cannot reinstate Manager or Director).
        Raises EmployeeNotFoundError when the target does not exist.
        Raises InvalidEmployeeError when the employee is not terminated.
        """
        principal = command.principal
        resolve_scope(principal, "employee")  # permission check

        # Fetch the current employee
        view = self._employees.find_view(command.employee_id)
        if view is None:
            raise EmployeeNotFoundError("employee does not exist")

        # Authorization: Manager cannot reinstate Manager or Director
        require_manageable(principal, view)

        employee = view.employee

        # Reinstate the employee (raises InvalidEmployeeError if not terminated)
        reinstated = employee.reinstate()

        # Save and return
        self._employees.update(reinstated, principal.session.employee_id)
        return self._employees.find_view(reinstated.id)
