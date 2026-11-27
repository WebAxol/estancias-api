from src.application.capacitation.assign.assign_command import (
    AssignCapacitationCommand,
)
from src.application.errors import (
    CapacitationAlreadyAssignedError,
    CapacitationNotFoundError,
    EmployeeNotFoundError,
)
from src.domain.models.access import Permission
from src.domain.models.employee import RecordMetadata
from src.domain.models.employee_capacitation import EmployeeCapacitation
from src.domain.policies.access_policy import (
    require,
    require_course_target,
    require_site,
)
from src.domain.ports.capacitation_repository import CapacitationRepository
from src.domain.ports.clock import Clock
from src.domain.ports.employee_capacitation_repository import (
    EmployeeCapacitationRepository,
)
from src.domain.ports.employee_repository import EmployeeRepository


class AssignCapacitationUseCase:
    def __init__(
        self,
        employees: EmployeeRepository,
        capacitations: CapacitationRepository,
        assignments: EmployeeCapacitationRepository,
        clock: Clock,
    ) -> None:
        self._employees = employees
        self._capacitations = capacitations
        self._assignments = assignments
        self._clock = clock

    def execute(self, command: AssignCapacitationCommand) -> EmployeeCapacitation:
        """Require a capacitation of an employee and return the pending assignment.

        Raises AccessDeniedError without `write.employee_capacitation.local`, when
        the employee belongs to another site, or when the course belongs to
        another site (Foundation-wide courses are allowed). Raises
        EmployeeNotFoundError or CapacitationNotFoundError when the target does
        not exist, and CapacitationAlreadyAssignedError when the employee already
        has this capacitation pending. A completed assignment does not block a
        new one. Nothing is saved on failure.
        """
        principal = command.principal
        require(principal, Permission.WRITE_EMPLOYEE_CAPACITATION_LOCAL)
        employee = self._employees.find_by_id(command.employee_id)
        if employee is None:
            raise EmployeeNotFoundError(f"employee {command.employee_id} does not exist")
        require_site(principal, "employee_capacitation", "write", employee.subsidiary_id)
        course = self._capacitations.find_by_id(command.capacitation_id)
        if course is None:
            raise CapacitationNotFoundError(
                f"capacitation {command.capacitation_id} does not exist"
            )
        require_course_target(principal, course.subsidiary_id)
        if self._assignments.find_pending(command.employee_id, command.capacitation_id):
            raise CapacitationAlreadyAssignedError(
                f"employee {command.employee_id} already has capacitation "
                f"{command.capacitation_id} pending"
            )
        now = self._clock.now()
        metadata = RecordMetadata(
            created_by=principal.employee_id,
            lastly_updated_by=principal.employee_id,
            created_at=now,
            lastly_updated_at=now,
        )
        return self._assignments.save(
            EmployeeCapacitation(
                employee_id=command.employee_id,
                capacitation_id=command.capacitation_id,
                metadata=metadata,
                due_at=command.due_at,
            )
        )
