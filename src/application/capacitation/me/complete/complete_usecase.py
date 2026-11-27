from src.application.capacitation.me.complete.complete_command import (
    CompleteMyAssignmentCommand,
)
from src.application.errors import AssignmentNotFoundError, AssignmentNotPendingError
from src.domain.models.capacitation_view import AssignmentView
from src.domain.ports.clock import Clock
from src.domain.ports.employee_capacitation_repository import (
    EmployeeCapacitationRepository,
)


class CompleteMyAssignmentUseCase:
    def __init__(
        self, assignments: EmployeeCapacitationRepository, clock: Clock
    ) -> None:
        self._assignments = assignments
        self._clock = clock

    def execute(self, command: CompleteMyAssignmentCommand) -> AssignmentView:
        """Mark the caller's pending assignment as completed at the server time.

        Needs no permission. Raises AssignmentNotFoundError when the assignment
        does not exist or belongs to another employee, and
        AssignmentNotPendingError when it is already completed.
        """
        current = self._assignments.find_by_id(command.assignment_id)
        if current is None or current.employee_id != command.principal.employee_id:
            raise AssignmentNotFoundError("assignment does not exist")
        if not current.is_pending:
            raise AssignmentNotPendingError("assignment is not pending")
        now = self._clock.now()
        if self._assignments.complete(command.assignment_id, now) is None:
            raise AssignmentNotPendingError("assignment is not pending")
        views = self._assignments.list_for_employee(
            command.principal.employee_id, False, now.date()
        )
        return next(v for v in views if v.assignment.id == command.assignment_id)
