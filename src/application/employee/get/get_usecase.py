from src.application.employee.get.get_command import GetEmployeeCommand
from src.application.errors import EmployeeNotFoundError
from src.domain.models.employee_view import EmployeeView
from src.domain.policies.access_policy import require_site, resolve_scope
from src.domain.ports.employee_repository import EmployeeRepository


class GetEmployeeUseCase:
    def __init__(self, employees: EmployeeRepository) -> None:
        self._employees = employees

    def execute(self, command: GetEmployeeCommand) -> EmployeeView:
        """Return the view of one employee within the caller's scope.

        Raises AccessDeniedError without a read.employee permission or when the
        target belongs to another site (local permission), and EmployeeNotFoundError
        when the employee does not exist.
        """
        principal = command.principal
        resolve_scope(principal, "employee")  # permission check before any lookup
        view = self._employees.find_view(command.employee_id)
        if view is None:
            raise EmployeeNotFoundError("employee does not exist")
        require_site(principal, "employee", "read", view.employee.subsidiary_id)
        return view
