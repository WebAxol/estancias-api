from src.application.employee.permission.override.override_command import (
    OverrideDeniedPermissionsCommand,
)
from src.application.errors import (
    EmployeeNotFoundError,
    PermissionNotDeniableError,
    SelfPermissionChangeError,
    TargetRoleNotSupportedError,
    UnknownPermissionError,
)
from src.domain.errors import AccessDeniedError
from src.domain.models.access import ALL_PERMISSIONS
from src.domain.models.permission_map import PermissionMap
from src.domain.models.role_name import RoleName
from src.domain.policies.access_policy import (
    permissions_not_overridable,
    require,
    require_site,
)
from src.domain.ports.denied_permission_repository import DeniedPermissionRepository
from src.domain.ports.employee_repository import EmployeeRepository
from src.domain.ports.role_repository import RoleRepository


class OverrideDeniedPermissionsUseCase:
    def __init__(
        self,
        employees: EmployeeRepository,
        roles: RoleRepository,
        denied_permissions: DeniedPermissionRepository,
    ) -> None:
        self._employees = employees
        self._roles = roles
        self._denied_permissions = denied_permissions

    def execute(self, command: OverrideDeniedPermissionsCommand) -> PermissionMap:
        """Replace the Denied_Set of a Coordinator and return the resulting
        Permission_Map (requirement 5.2, 5.5).

        Validates, in order, and raises on the first failing check only
        (requirement 7.7):

        1. Caller authorization, scope-independent part: the caller must hold
           `write.employee_permission` and at least one of
           `write.employee.local`/`write.employee.global` (6.1, 6.2).
        2. Target existence and active status: EmployeeNotFoundError when the
           target does not exist or is terminated (6.7, 6.8).
        3. Site match, now that the target's subsidiary is known: a caller
           with only the local scope permission must target their own
           subsidiary (6.3, 6.4, 6.5, 6.6, 6.10).
        4. Target role is Coordinator, and the caller is not the target
           (7.1, 7.5).
        5. Submitted permission names: each must exist in the permission
           catalogue, belong to the Coordinator role's Role_Permissions, and
           be Overridable for the target's role, per
           RoleRepository.overridable_permissions_for (7.2, 7.3, 7.4, 12.1,
           12.2, 12.4, 12.5, 12.6, 12.7, 12.8).

        Duplicates in the submission are treated as one entry (7.9).
        """
        principal = command.principal

        # 1. Caller authorization, scope-independent part (6.1, 6.2). The
        # target's subsidiary is not known yet, so the site itself cannot be
        # checked here; only that the caller holds a matching scope permission.
        require(principal, "write.employee_permission")
        if not principal.has("write.employee.global") and not principal.has(
            "write.employee.local"
        ):
            raise AccessDeniedError("access denied")

        # 2. Target existence and active status (6.7, 6.8).
        view = self._employees.find_view(command.target_employee_id)
        if view is None or view.employee.terminated_at is not None:
            raise EmployeeNotFoundError("employee does not exist")

        # 3. Site match, now that the target's subsidiary is known (6.3-6.6, 6.10).
        require_site(principal, "employee", "write", view.employee.subsidiary_id)

        # 4. Target role and self-change (7.1, 7.5).
        if view.role_name is not RoleName.COORDINATOR:
            raise TargetRoleNotSupportedError("target employee is not a Coordinator")
        if view.employee.id == principal.employee_id:
            raise SelfPermissionChangeError(
                "a caller cannot change their own permissions"
            )

        # 5. Submitted permission names (7.2, 7.3, 7.4).
        coordinator_permissions = self._roles.permissions_for(view.employee.role_id)
        submitted = command.denied_permissions

        unknown = sorted({name for name in submitted if name not in ALL_PERMISSIONS})
        if unknown:
            raise UnknownPermissionError(
                f"unknown permission name(s): {', '.join(unknown)}"
            )

        not_in_baseline = sorted(
            {name for name in submitted if name not in coordinator_permissions}
        )
        if not_in_baseline:
            raise PermissionNotDeniableError(
                f"permission(s) not in the Coordinator role: {', '.join(not_in_baseline)}"
            )

        overridable = self._roles.overridable_permissions_for(view.employee.role_id)
        not_overridable = sorted(
            permissions_not_overridable(frozenset(submitted), overridable)
        )
        if not_overridable:
            raise PermissionNotDeniableError(
                f"permission(s) not overridable: {', '.join(not_overridable)}"
            )

        # 6. Deduplicate (7.9) and replace the Denied_Set.
        denied_set = frozenset(submitted)
        self._denied_permissions.replace(
            view.employee.id, denied_set, principal.employee_id
        )

        # 7. Permission_Map built from the Coordinator baseline and the Denied_Set
        # just stored (5.5).
        return {
            permission_name: permission_name not in denied_set
            for permission_name in coordinator_permissions
        }
