from src.application.errors import AuthenticationError
from src.application.session.profile.profile_command import ProfileCommand
from src.domain.models.profile import Profile
from src.domain.ports.employee_repository import EmployeeRepository


class ProfileUseCase:
    def __init__(self, employees: EmployeeRepository) -> None:
        self._employees = employees

    def execute(self, command: ProfileCommand) -> Profile:
        """Return the caller's profile, the same one login returns.

        Role, site, room and permissions come from the confirmed principal.
        `role_alias` and `subsidiary_name` stay None and `privacy_notice_accepted`
        stays False until their repositories are wired (tasks 20 and 22).
        Raises AuthenticationError when the employee no longer exists.
        """
        principal = command.principal
        employee = self._employees.find_by_id(principal.employee_id)
        if employee is None:
            raise AuthenticationError("invalid session")
        return Profile(
            employee_id=employee.id,
            name=employee.name,
            email=employee.email,
            role_id=principal.session.role_id,
            role_name=principal.role_name,
            role_alias=None,
            subsidiary_id=principal.subsidiary_id,
            subsidiary_name=None,
            room_id=principal.room_id,
            permissions=principal.permissions,
            privacy_notice_accepted=False,
        )
