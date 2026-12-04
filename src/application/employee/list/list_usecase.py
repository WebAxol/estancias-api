from dataclasses import dataclass

from src.application.employee.list.list_command import ListEmployeesCommand
from src.application.errors import SubsidiaryNotFoundError
from src.domain.models.employee_view import EmployeeFilter, EmployeeView
from src.domain.models.paging import PageResult
from src.domain.models.permission_map import PermissionMap
from src.domain.models.principal import Principal
from src.domain.models.role_name import RoleName
from src.domain.policies.access_policy import require_permission_read, resolve_scope
from src.domain.ports.denied_permission_repository import DeniedPermissionRepository
from src.domain.ports.employee_repository import EmployeeRepository
from src.domain.ports.role_repository import RoleRepository
from src.domain.ports.subsidiary_repository import SubsidiaryRepository


@dataclass(frozen=True)
class EmployeeListResult:
    """One page of employees, plus each Coordinator's permission map.

    `permissions` maps employee id to a PermissionMap for a Coordinator row,
    to None for every other row, and is empty entirely when `with_permissions`
    was false (requirement 4.2, 4.13).
    """

    page: PageResult[EmployeeView]
    permissions: dict[int, PermissionMap | None]


class ListEmployeesUseCase:
    def __init__(
        self,
        employees: EmployeeRepository,
        subsidiaries: SubsidiaryRepository,
        roles: RoleRepository,
        denied_permissions: DeniedPermissionRepository,
    ) -> None:
        self._employees = employees
        self._subsidiaries = subsidiaries
        self._roles = roles
        self._denied_permissions = denied_permissions

    def execute(self, command: ListEmployeesCommand) -> EmployeeListResult:
        """Return one page of the employees the caller may see (requirement 3.2).

        Raises AccessDeniedError when the caller has no read.employee permission or
        asks for another site under the local permission, and SubsidiaryNotFoundError
        when a caller with the global permission asks for a site that does not exist.

        When `command.with_permissions` is true, also requires `read.employee_permission`
        (requirement 4.3) and attaches a PermissionMap for every Coordinator in the
        page (requirements 4.10-4.14).
        """
        if command.with_permissions:
            require_permission_read(command.principal)
        scope = resolve_scope(
            command.principal, "employee", command.subsidiary_id
        )
        if (
            command.subsidiary_id is not None
            and self._subsidiaries.find_by_id(command.subsidiary_id) is None
        ):
            raise SubsidiaryNotFoundError("subsidiary does not exist")
        page = self._employees.list_views(
            EmployeeFilter(
                scope=scope,
                room_id=command.room_id,
                personnel_type_id=command.personnel_type_id,
                role_id=command.role_id,
                active=command.active,
            ),
            command.page,
        )
        permissions = (
            self._build_permissions(page, command.principal)
            if command.with_permissions
            else {}
        )
        return EmployeeListResult(page=page, permissions=permissions)

    def _build_permissions(
        self, page: PageResult[EmployeeView], principal: Principal
    ) -> dict[int, PermissionMap | None]:
        """One PermissionMap per Coordinator in the page, None for every other
        row (requirement 4.13), loading the page's Denied_Sets with exactly one
        query when the page has at least one Coordinator (requirement 4.14).

        A Manager caller only receives the Overridable permissions of the
        Coordinator role: the map's keys are restricted to
        `RoleRepository.overridable_permissions_for(role_id)` instead of the
        full Coordinator baseline. Every other caller role keeps the full
        Coordinator permission set."""
        result: dict[int, PermissionMap | None] = {
            view.employee.id: None for view in page.items
        }
        coordinators = [
            view for view in page.items if view.role_name is RoleName.COORDINATOR
        ]
        if not coordinators:
            return result
        denied_by_employee = self._denied_permissions.denied_for_many(
            [view.employee.id for view in coordinators]
        )
        role_permissions = self._roles.permissions_for(coordinators[0].employee.role_id)
        if principal.role_name is RoleName.MANAGER:
            overridable = self._roles.overridable_permissions_for(
                coordinators[0].employee.role_id
            )
            role_permissions = role_permissions & overridable
        for view in coordinators:
            denied = denied_by_employee.get(view.employee.id, frozenset())
            result[view.employee.id] = {
                permission: permission not in denied for permission in role_permissions
            }
        return result
