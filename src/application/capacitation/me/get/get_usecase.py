from src.application.capacitation.me.get.get_command import GetMyAssignmentCommand
from src.application.errors import AssignmentNotFoundError
from src.domain.models.capacitation_view import AssignmentView
from src.domain.ports.clock import Clock
from src.domain.ports.employee_capacitation_repository import (
    EmployeeCapacitationRepository,
)


class GetMyAssignmentUseCase:
    def __init__(
        self, assignments: EmployeeCapacitationRepository, clock: Clock
    ) -> None:
        self._assignments = assignments
        self._clock = clock

    def execute(self, command: GetMyAssignmentCommand) -> AssignmentView:
        """Return one of the caller's assignments with its course details.

        Needs no permission. Raises AssignmentNotFoundError when the assignment
        does not exist or belongs to another employee, so its existence is not revealed.
        """
        mine = self._assignments.list_for_employee(
            command.principal.employee_id, False, self._clock.now().date()
        )
        view = next((v for v in mine if v.assignment.id == command.assignment_id), None)
        if view is None:
            raise AssignmentNotFoundError("assignment does not exist")
        return view
