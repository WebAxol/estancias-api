from dataclasses import replace

from src.application.employee.update.update_command import UpdateEmployeeCommand
from src.application.errors import (
    EmployeeNotFoundError,
    RoomNotFoundError,
    SubsidiaryNotFoundError,
)
from src.domain.models.employee_view import EmployeeView
from src.domain.policies.access_policy import (
    require_assignable_role,
    require_manageable,
    resolve_scope,
)
from src.domain.ports.employee_repository import EmployeeRepository
from src.domain.ports.role_repository import RoleRepository
from src.domain.ports.subsidiary_repository import SubsidiaryRepository


class UpdateEmployeeUseCase:
    def __init__(
        self,
        employees: EmployeeRepository,
        roles: RoleRepository,
        subsidiaries: SubsidiaryRepository,
    ) -> None:
        self._employees = employees
        self._roles = roles
        self._subsidiaries = subsidiaries

    def execute(self, command: UpdateEmployeeCommand) -> EmployeeView:
        """Update the target employee's fields (requirement 4.8).

        Raises AccessDeniedError when the caller has no write.employee permission or
        cannot manage the target, and EmployeeNotFoundError when the target does not
        exist. Raises SubsidiaryNotFoundError or RoomNotFoundError when the new values
        do not exist.
        """
        principal = command.principal
        resolve_scope(principal, "employee")  # permission check

        # Fetch the current employee
        view = self._employees.find_view(command.employee_id)
        if view is None:
            raise EmployeeNotFoundError("employee does not exist")

        employee = view.employee
        require_manageable(principal, view)

        # Build the updated employee
        updates = {}
        if command.name is not None:
            updates["name"] = command.name
        if command.personnel_type_id is not None:
            updates["personnel_type_id"] = command.personnel_type_id
        if command.room_id is not None:
            updates["room_id"] = command.room_id
        if command.schedule_id is not None:
            updates["schedule_id"] = command.schedule_id

        # Check role and site changes with authorization
        new_role_id = command.role_id if command.role_id is not None else employee.role_id
        new_site_id = (
            command.subsidiary_id
            if command.subsidiary_id is not None
            else employee.subsidiary_id
        )

        if command.role_id is not None or command.subsidiary_id is not None:
            role = self._roles.find_by_id(new_role_id)
            if role is None:
                # This should not happen with valid role_id, but check for safety
                raise EmployeeNotFoundError("role does not exist")
            require_assignable_role(principal, role.name, new_site_id)
            if command.role_id is not None:
                updates["role_id"] = command.role_id
            if command.subsidiary_id is not None:
                updates["subsidiary_id"] = command.subsidiary_id

        # Check site exists when changing it
        if command.subsidiary_id is not None:
            if self._subsidiaries.find_by_id(command.subsidiary_id) is None:
                raise SubsidiaryNotFoundError("subsidiary does not exist")

        # Check room belongs to the target site
        if command.room_id is not None:
            room = self._subsidiaries.find_room(command.room_id)
            if room is None:
                raise RoomNotFoundError("room does not exist")
            if room.subsidiary_id != new_site_id:
                raise RoomNotFoundError(
                    "room does not belong to the employee's subsidiary"
                )

        updated_employee = replace(employee, **updates)
        self._employees.update(updated_employee, principal.session.employee_id)
        return self._employees.find_view(updated_employee.id)
