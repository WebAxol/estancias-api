from abc import ABC, abstractmethod

from src.domain.models.role import Role


class RoleRepository(ABC):
    @abstractmethod
    def find_by_id(self, role_id: int) -> Role | None:
        """Return the role with this id, or None when it does not exist or is not
        one of the four assignable roles (the Null role, id 0, returns None)."""

    @abstractmethod
    def permissions_for(self, role_id: int) -> frozenset[str]:
        """Return the permission names of the role, or an empty set when it has none."""

    @abstractmethod
    def overridable_permissions_for(self, role_id: int) -> frozenset[str]:
        """Return the permission names of the role whose RolePermission row has
        overridable set to true, or an empty set when it has none."""
