from src.application.employee.register.register_command import RegisterEmployeeCommand
from src.application.errors import (
    EmailAlreadyRegisteredError,
    InvalidCommandError,
    RoomNotFoundError,
    SubsidiaryNotFoundError,
)
from src.domain.models.employee import Employee
from src.domain.models.employee_view import EmployeeView
from src.domain.policies.access_policy import require_assignable_role
from src.domain.ports.employee_repository import EmployeeRepository
from src.domain.ports.password_hasher import PasswordHasher
from src.domain.ports.role_repository import RoleRepository
from src.domain.ports.subsidiary_repository import SubsidiaryRepository


class RegisterEmployeeUseCase:
    def __init__(
        self,
        employees: EmployeeRepository,
        roles: RoleRepository,
        subsidiaries: SubsidiaryRepository,
        hasher: PasswordHasher,
    ) -> None:
        self._employees = employees
        self._roles = roles
        self._subsidiaries = subsidiaries
        self._hasher = hasher

    def execute(self, command: RegisterEmployeeCommand) -> EmployeeView:
        """Register a new employee and return its view.

        Raises AccessDeniedError when the role or site breaks the assignment rule
        (requirements 3.4), InvalidCommandError when the role does not exist or the
        room belongs to another site, SubsidiaryNotFoundError or RoomNotFoundError
        for unknown ids, and EmailAlreadyRegisteredError when the email is taken
        (ignoring case).
        """
        principal = command.principal
        role = self._roles.find_by_id(command.role_id)
        if role is None:
            raise InvalidCommandError("role_id does not exist")
        target_site = (
            command.subsidiary_id
            if command.subsidiary_id is not None
            else principal.subsidiary_id
        )
        require_assignable_role(principal, role.name, target_site)
        if target_site is None:
            raise InvalidCommandError("subsidiary_id is required")
        if self._subsidiaries.find_by_id(target_site) is None:
            raise SubsidiaryNotFoundError("subsidiary does not exist")
        if command.room_id is not None:
            room = self._subsidiaries.find_room(command.room_id)
            if room is None:
                raise RoomNotFoundError("room does not exist")
            if room.subsidiary_id != target_site:
                raise InvalidCommandError("room does not belong to the subsidiary")
        if self._employees.find_by_email(command.email) is not None:
            raise EmailAlreadyRegisteredError("email is already registered")
        employee = Employee(
            subsidiary_id=target_site,
            role_id=command.role_id,
            name=command.name,
            email=command.email,
            password_hash=self._hasher.hash(command.password),
            personnel_type_id=command.personnel_type_id,
            room_id=command.room_id,
            schedule_id=command.schedule_id,
            hired_at=command.hired_at,
        )
        saved = self._employees.save(employee, principal.employee_id)
        return self._employees.find_view(saved.id)
