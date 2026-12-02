from src.application.errors import AuthenticationError
from src.application.session.profile.profile_command import ProfileCommand
from src.domain.models.profile import Profile
from src.domain.ports.employee_repository import EmployeeRepository
from src.domain.ports.subsidiary_repository import SubsidiaryRepository


class ProfileUseCase:
    def __init__(
        self, employees: EmployeeRepository, subsidiaries: SubsidiaryRepository
    ) -> None:
        self._employees = employees
        self._subsidiaries = subsidiaries

    def execute(self, command: ProfileCommand) -> Profile:
        """Return the caller's profile, the same one login returns.

        Role, site, room and permissions come from the confirmed principal.
        `role_alias` stays None and `privacy_notice_accepted` stays False until their
        repositories are wired (tasks 20 and 22). `subsidiary` is the caller's site.
        Raises AuthenticationError when the employee no longer exists.
        """
        principal = command.principal
        employee = self._employees.find_by_id(principal.employee_id)
        if employee is None:
            raise AuthenticationError("invalid session")
        site = (
            self._subsidiaries.find_by_id(principal.subsidiary_id)
            if principal.subsidiary_id is not None and principal.subsidiary_id > 0
            else None
        )
        return Profile(
            employee_id=employee.id,
            name=employee.name,
            email=employee.email,
            role_id=principal.session.role_id,
            role_name=principal.role_name,
            role_alias=None,
            subsidiary_id=principal.subsidiary_id,
            room_id=principal.room_id,
            permissions=principal.permissions,
            privacy_notice_accepted=False,
            subsidiary=site,
        )
