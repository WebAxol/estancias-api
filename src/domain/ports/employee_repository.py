from abc import ABC, abstractmethod

from src.domain.models.employee import Employee
from src.domain.models.employee_view import (
    EmployeeFilter,
    EmployeeSessionState,
    EmployeeView,
)
from src.domain.models.paging import Page, PageResult


class EmployeeRepository(ABC):
    @abstractmethod
    def find_by_email(self, email: str) -> Employee | None:
        """Return the employee with this email, or None when it does not exist."""

    @abstractmethod
    def find_by_id(self, employee_id: int) -> Employee | None:
        """Return the employee with this id, or None when it does not exist."""

    @abstractmethod
    def save(self, employee: Employee, actor_id: int | None) -> Employee:
        """Persist a new employee and return it with its generated `id` set.
        `actor_id` is the employee who acts (recorded in the change history), or
        None for the bootstrap administrator."""

    @abstractmethod
    def update(self, employee: Employee, actor_id: int | None) -> None:
        """Write every mutable field of an existing employee (`employee.id` must be set).
        `actor_id` is recorded in the change history."""

    @abstractmethod
    def find_view(self, employee_id: int) -> EmployeeView | None:
        """Return the read model of the employee, or None when it does not exist."""

    @abstractmethod
    def list_by_ids(self, employee_ids: list[int]) -> list[Employee]:
        """Return the employees that exist among `employee_ids`, in one query,
        ordered by id. Unknown ids are left out."""

    @abstractmethod
    def list_views(
        self, filter: EmployeeFilter, page: Page
    ) -> PageResult[EmployeeView]:
        """Return one page of employees matching the filter, ordered by id,
        with the total number of matches."""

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
