from src.application.capacitation.me.list.list_command import ListMyAssignmentsCommand
from src.domain.models.capacitation_view import AssignmentView
from src.domain.ports.clock import Clock
from src.domain.ports.employee_capacitation_repository import (
    EmployeeCapacitationRepository,
)


class ListMyAssignmentsUseCase:
    def __init__(
        self, assignments: EmployeeCapacitationRepository, clock: Clock
    ) -> None:
        self._assignments = assignments
        self._clock = clock

    def execute(self, command: ListMyAssignmentsCommand) -> list[AssignmentView]:
        """Return the caller's assignments ordered by id, only pending ones by default.

        Needs no permission, since it only reads the caller's own data.
        `overdue` is evaluated against the server's current date.
        """
        return self._assignments.list_for_employee(
            command.principal.employee_id,
            command.pending,
            self._clock.now().date(),
        )
