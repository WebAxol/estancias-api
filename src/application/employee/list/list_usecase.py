from src.application.employee.list.list_command import ListEmployeesCommand
from src.application.errors import SubsidiaryNotFoundError
from src.domain.models.employee_view import EmployeeFilter, EmployeeView
from src.domain.models.paging import PageResult
from src.domain.policies.access_policy import resolve_scope
from src.domain.ports.employee_repository import EmployeeRepository
from src.domain.ports.subsidiary_repository import SubsidiaryRepository


class ListEmployeesUseCase:
    def __init__(
        self, employees: EmployeeRepository, subsidiaries: SubsidiaryRepository
    ) -> None:
        self._employees = employees
        self._subsidiaries = subsidiaries

    def execute(self, command: ListEmployeesCommand) -> PageResult[EmployeeView]:
        """Return one page of the employees the caller may see (requirement 3.2).

        Raises AccessDeniedError when the caller has no read.employee permission or
        asks for another site under the local permission, and SubsidiaryNotFoundError
        when a caller with the global permission asks for a site that does not exist.
        """
        scope = resolve_scope(
            command.principal, "employee", command.subsidiary_id
        )
        if (
            command.subsidiary_id is not None
            and self._subsidiaries.find_by_id(command.subsidiary_id) is None
        ):
            raise SubsidiaryNotFoundError("subsidiary does not exist")
        return self._employees.list_views(
            EmployeeFilter(
                scope=scope,
                room_id=command.room_id,
                personnel_type_id=command.personnel_type_id,
                role_id=command.role_id,
                active=command.active,
            ),
            command.page,
        )
