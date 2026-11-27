from src.application.coordinator.incidents.incidents_command import (
    CoordinatorIncidentsCommand,
)
from src.application.errors import EmployeeNotFoundError
from src.domain.models.incident_view import IncidentFilter, IncidentView
from src.domain.models.paging import PageResult
from src.domain.models.role_name import RoleName
from src.domain.policies.access_policy import require_site, resolve_scope
from src.domain.ports.employee_repository import EmployeeRepository
from src.domain.ports.incident_query import IncidentQuery
class CoordinatorIncidentsUseCase:
    def __init__(self, employees: EmployeeRepository, incidents: IncidentQuery) -> None:
        self._employees = employees
        self._incidents = incidents
    def execute(self, command: CoordinatorIncidentsCommand) -> PageResult[IncidentView]:
        """Return one page of the incidents registered by a coordinator, newest first.
        Raises AccessDeniedError without `read.coordinator.*` (a Coordinator or
        Employee) or when the coordinator belongs to another site than a Manager's,
        and EmployeeNotFoundError when the id is not an employee with the Coordinator role.
        """
        principal = command.principal
        scope = resolve_scope(principal, "coordinator")  # permission check before any lookup
        view = self._employees.find_view(command.coordinator_id)
        if view is None or view.role_name is not RoleName.COORDINATOR:
            raise EmployeeNotFoundError("coordinator does not exist")
        require_site(principal, "coordinator", "read", view.employee.subsidiary_id)
        return self._incidents.list(
            IncidentFilter(scope=scope, registered_by=command.coordinator_id),
            command.page,
        )
