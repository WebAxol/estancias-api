from src.application.capacitation.assignment.list.list_command import (
    ListAssignmentsCommand,
)
from src.application.errors import SubsidiaryNotFoundError
from src.domain.models.capacitation_view import AssignmentFilter, AssignmentView
from src.domain.models.paging import PageResult
from src.domain.policies.access_policy import resolve_scope
from src.domain.ports.clock import Clock
from src.domain.ports.employee_capacitation_repository import (
    EmployeeCapacitationRepository,
)
from src.domain.ports.subsidiary_repository import SubsidiaryRepository


class ListAssignmentsUseCase:
    def __init__(
        self,
        assignments: EmployeeCapacitationRepository,
        subsidiaries: SubsidiaryRepository,
        clock: Clock,
    ) -> None:
        self._assignments = assignments
        self._subsidiaries = subsidiaries
        self._clock = clock

    def execute(self, command: ListAssignmentsCommand) -> PageResult[AssignmentView]:
        """Return one page of assignments of the employees inside the caller's scope.

        A Coordinator or Manager sees their own site and a Director every site.
        `overdue` is evaluated against the server's current date.
        Raises AccessDeniedError without `read.employee_capacitation.*` or when a
        local caller asks for another site, and SubsidiaryNotFoundError when a
        requested site does not exist.
        """
        scope = resolve_scope(
            command.principal, "employee_capacitation", command.subsidiary_id
        )
        if command.subsidiary_id is not None:
            if self._subsidiaries.find_by_id(command.subsidiary_id) is None:
                raise SubsidiaryNotFoundError("subsidiary does not exist")
        return self._assignments.list(
            AssignmentFilter(
                scope=scope,
                today=self._clock.now().date(),
                subsidiary_id=command.subsidiary_id,
                capacitation_id=command.capacitation_id,
                employee_id=command.employee_id,
                is_pending=command.is_pending,
                overdue=command.overdue,
            ),
            command.page,
        )
