from dataclasses import replace
from datetime import date

from src.application.employee.terminate.terminate_command import (
    TerminateEmployeeCommand,
)
from src.application.errors import EmployeeNotFoundError
from src.domain.models.employee_view import EmployeeView
from src.domain.policies.access_policy import require_manageable, resolve_scope
from src.domain.ports.employee_repository import EmployeeRepository


class TerminateEmployeeUseCase:
    def __init__(self, employees: EmployeeRepository) -> None:
        self._employees = employees

    def execute(self, command: TerminateEmployeeCommand) -> EmployeeView:
        """Terminate the target employee (requirement 1.4, 4, 13.3).

        Raises AccessDeniedError when the caller has no write.employee permission or
        cannot manage the target (Manager cannot terminate Manager or Director).
        Raises EmployeeNotFoundError when the target does not exist or is already
        terminated.
        """
        principal = command.principal
        resolve_scope(principal, "employee")  # permission check

        # Fetch the current employee
        view = self._employees.find_view(command.employee_id)
        if view is None:
            raise EmployeeNotFoundError("employee does not exist")

        # Authorization: Manager cannot terminate Manager or Director
        require_manageable(principal, view)

        employee = view.employee
        terminated_at = command.terminated_at if command.terminated_at else date.today()

        # Terminate the employee
        terminated = employee.terminate(on=terminated_at, reason=command.reason)

        # Erase personal data, keeping the historical record
        terminated = replace(
            terminated,
            name="EXEMPLEADO",
            email=f"terminated{terminated.id}@internal.com",
        )
        # Save and return
        self._employees.update(terminated, principal.session.employee_id)
        return self._employees.find_view(terminated.id)
