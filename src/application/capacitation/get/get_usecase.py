from src.application.capacitation.get.get_command import GetCapacitationCommand
from src.application.errors import CapacitationNotFoundError
from src.domain.errors import AccessDeniedError
from src.domain.models.capacitation_view import CapacitationView
from src.domain.policies.access_policy import FOUNDATION_SUBSIDIARY_ID, course_scope
from src.domain.ports.capacitation_repository import CapacitationRepository
from src.domain.ports.employee_repository import EmployeeRepository


class GetCapacitationUseCase:
    def __init__(
        self, capacitations: CapacitationRepository, employees: EmployeeRepository
    ) -> None:
        self._capacitations = capacitations
        self._employees = employees

    def execute(self, command: GetCapacitationCommand) -> CapacitationView:
        """Return one course with its creator's name, when it is inside the caller's scope.

        Raises AccessDeniedError without a read.capacitation permission or when
        the course belongs to another site (Foundation-wide courses are visible
        to every site), and CapacitationNotFoundError when it does not exist.
        """
        scope = course_scope(command.principal)  # permission check before any lookup
        course = self._capacitations.find_by_id(command.capacitation_id)
        if course is None:
            raise CapacitationNotFoundError("capacitation does not exist")
        if not scope.all_sites and not (
            course.subsidiary_id == scope.subsidiary_id
            or (
                scope.include_foundation
                and course.subsidiary_id == FOUNDATION_SUBSIDIARY_ID
            )
        ):
            raise AccessDeniedError("access denied")
        author = self._employees.find_by_id(course.metadata.created_by)
        return CapacitationView(course, author.name if author else None)
