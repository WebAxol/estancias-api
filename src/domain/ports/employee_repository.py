from abc import ABC, abstractmethod

from src.domain.models.employee import Employee


class EmployeeRepository(ABC):
    @abstractmethod
    def find_by_email(self, email: str) -> Employee | None:
        """Return the employee with this email, or None when it does not exist."""
