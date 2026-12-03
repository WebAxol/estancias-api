from abc import ABC, abstractmethod


class DeniedPermissionRepository(ABC):
    @abstractmethod
    def denied_for(self, employee_id: int) -> frozenset[str]:
        """Permission names denied for this employee. Empty set when none."""

    @abstractmethod
    def denied_for_many(self, employee_ids: list[int]) -> dict[int, frozenset[str]]:
        """One query. Only employees with at least one deny appear as keys."""

    @abstractmethod
    def replace(
        self, employee_id: int, permission_names: frozenset[str], actor_id: int
    ) -> None:
        """Replace the Denied_Set of employee_id with permission_names in one
        transaction, together with an EmployeeChange row of type
        'PERMISSIONS_OVERRIDDEN', unless the set is unchanged (requirement 5.4,
        8.3). Raises IntegrityRuleError translated from the DB trigger when a
        row would violate the Coordinator-only or role-baseline-only rule."""
