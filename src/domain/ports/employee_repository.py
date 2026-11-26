from abc import ABC, abstractmethod

from src.domain.models.employee import Employee
from src.domain.models.employee_view import EmployeeSessionState


class EmployeeRepository(ABC):
    @abstractmethod
    def find_by_email(self, email: str) -> Employee | None:
        """Return the employee with this email, or None when it does not exist."""

    @abstractmethod
    def find_by_id(self, employee_id: int) -> Employee | None:
        """Return the employee with this id, or None when it does not exist."""

    @abstractmethod
    def save(self, employee: Employee) -> Employee:
        """Persist a new employee and return it with its generated `id` set."""

    @abstractmethod
    def list_by_subsidiary(self, subsidiary_id: int) -> list[Employee]:
        """Return every employee of the subsidiary, or an empty list when there are none."""

    @abstractmethod
    def list_by_room(self, room_id: int) -> list[Employee]:
        """Return every employee assigned to the room, or an empty list when there are none."""

    @abstractmethod
    def find_session_state(self, employee_id: int) -> EmployeeSessionState | None:
        """Return the current room, site, termination and last change time of the
        employee, or None when the employee does not exist."""

    @abstractmethod
    def update_password(self, employee_id: int, password_hash: str) -> None:
        """Replace the stored password hash of the employee."""
