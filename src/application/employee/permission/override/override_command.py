from dataclasses import dataclass

from src.application.errors import InvalidCommandError
from src.domain.models.principal import Principal


@dataclass(frozen=True)
class OverrideDeniedPermissionsCommand:
    """Command to replace the Denied_Set of one Coordinator.

    `denied_permissions` is the submitted list of permission names, as
    submitted and possibly containing duplicates (requirement 5.9);
    deduplication and validation against the permission catalogue and the
    Coordinator role's Role_Permissions happen in the use case, not here.
    """

    principal: Principal
    target_employee_id: int
    denied_permissions: list[str]

    def __post_init__(self) -> None:
        if not isinstance(self.principal, Principal):
            raise InvalidCommandError("principal is required")
        if (
            not isinstance(self.target_employee_id, int)
            or isinstance(self.target_employee_id, bool)
            or self.target_employee_id <= 0
        ):
            raise InvalidCommandError("target_employee_id must be a positive integer")
        if not isinstance(self.denied_permissions, list) or any(
            not isinstance(name, str) for name in self.denied_permissions
        ):
            raise InvalidCommandError("denied_permissions must be a list of strings")
