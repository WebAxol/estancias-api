from abc import ABC, abstractmethod

from src.domain.models.employee_capacitation import EmployeeCapacitation


class EmployeeCapacitationRepository(ABC):
    @abstractmethod
    def find_pending(
        self, employee_id: int, capacitation_id: int
    ) -> EmployeeCapacitation | None:
        """Return the pending assignment of the capacitation to the employee, or None when there is none."""

    @abstractmethod
    def save(self, assignment: EmployeeCapacitation) -> EmployeeCapacitation:
        """Persist a new assignment and return it with its generated `id` set."""
