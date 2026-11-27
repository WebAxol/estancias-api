from abc import ABC, abstractmethod
from datetime import date, datetime

from src.domain.models.capacitation_view import AssignmentFilter, AssignmentView
from src.domain.models.employee_capacitation import EmployeeCapacitation
from src.domain.models.paging import Page, PageResult


class EmployeeCapacitationRepository(ABC):
    @abstractmethod
    def find_pending(
        self, employee_id: int, capacitation_id: int
    ) -> EmployeeCapacitation | None:
        """Return the pending assignment of the capacitation to the employee, or None when there is none."""

    @abstractmethod
    def find_by_id(self, assignment_id: int) -> EmployeeCapacitation | None:
        """Return the assignment with this id, or None when it does not exist."""

    @abstractmethod
    def save(self, assignment: EmployeeCapacitation) -> EmployeeCapacitation:
        """Persist a new assignment and return it with its generated `id` set."""

    @abstractmethod
    def complete(self, assignment_id: int, at: datetime) -> EmployeeCapacitation | None:
        """Mark a pending assignment as completed at `at` and return it.

        Returns None, changing nothing, when the assignment does not exist or is
        no longer pending.
        """

    @abstractmethod
    def list_for_employee(
        self, employee_id: int, pending_only: bool, today: date
    ) -> list[AssignmentView]:
        """Return the employee's assignments ordered by id, only the pending
        ones when `pending_only`. `overdue` is evaluated against `today`."""

    @abstractmethod
    def list(
        self, filter: AssignmentFilter, page: Page
    ) -> PageResult[AssignmentView]:
        """Return one page of assignments matching the filter, ordered by id,
        with the total number of matches."""
