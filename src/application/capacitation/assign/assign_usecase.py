from src.application.capacitation.assign.assign_command import (
    AssignCapacitationCommand,
)
from src.application.errors import (
    AuthenticationError,
    CapacitationAlreadyAssignedError,
    CapacitationNotFoundError,
    EmployeeNotFoundError,
    ForbiddenError,
)
from src.domain.models.employee import RecordMetadata
from src.domain.models.employee_capacitation import EmployeeCapacitation
from src.domain.ports.capacitation_repository import CapacitationRepository
from src.domain.ports.clock import Clock
from src.domain.ports.employee_capacitation_repository import (
    EmployeeCapacitationRepository,
)
from src.domain.ports.employee_repository import EmployeeRepository
from src.domain.ports.revoked_token_cache import RevokedTokenCache


class AssignCapacitationUseCase:
    def __init__(
        self,
        employees: EmployeeRepository,
        capacitations: CapacitationRepository,
        assignments: EmployeeCapacitationRepository,
        revoked_tokens: RevokedTokenCache,
        clock: Clock,
    ) -> None:
        self._employees = employees
        self._capacitations = capacitations
        self._assignments = assignments
        self._revoked_tokens = revoked_tokens
        self._clock = clock

    def execute(self, command: AssignCapacitationCommand) -> EmployeeCapacitation:
        """Require a capacitation of an employee and return the pending assignment.

        Raises AuthenticationError when the session is expired or revoked,
        EmployeeNotFoundError when the caller or the employee does not exist,
        CapacitationNotFoundError when the capacitation does not exist,
        ForbiddenError when the employee belongs to another subsidiary than the
        caller, and CapacitationAlreadyAssignedError when the employee already
        has this capacitation pending. Nothing is saved on failure.
        """
        session = command.session
        now = self._clock.now()
        if session.is_expired(now) or self._revoked_tokens.is_revoked(session.token_id):
            raise AuthenticationError("invalid session")

        caller = self._employees.find_by_id(session.employee_id)
        if caller is None:
            raise EmployeeNotFoundError("caller does not exist")

        employee = self._employees.find_by_id(command.employee_id)
        if employee is None:
            raise EmployeeNotFoundError(f"employee {command.employee_id} does not exist")
        if employee.subsidiary_id != caller.subsidiary_id:
            raise ForbiddenError(
                f"employee {command.employee_id} belongs to another subsidiary"
            )

        if self._capacitations.find_by_id(command.capacitation_id) is None:
            raise CapacitationNotFoundError(
                f"capacitation {command.capacitation_id} does not exist"
            )
        if self._assignments.find_pending(command.employee_id, command.capacitation_id):
            raise CapacitationAlreadyAssignedError(
                f"employee {command.employee_id} already has capacitation "
                f"{command.capacitation_id} pending"
            )

        metadata = RecordMetadata(
            created_by=caller.id,
            lastly_updated_by=caller.id,
            created_at=now,
            lastly_updated_at=now,
        )
        return self._assignments.save(
            EmployeeCapacitation(
                employee_id=command.employee_id,
                capacitation_id=command.capacitation_id,
                metadata=metadata,
            )
        )
