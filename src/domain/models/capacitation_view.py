from dataclasses import dataclass
from datetime import date

from src.domain.models.access import Scope
from src.domain.models.capacitation import Capacitation
from src.domain.models.employee_capacitation import EmployeeCapacitation


@dataclass(frozen=True)
class CapacitationView:
    """A course with the name of the employee who created it.

    `created_by_name` is None when the creator cannot be found.
    """

    capacitation: Capacitation
    created_by_name: str | None


@dataclass(frozen=True)
class AssignmentView:
    """Read model of one assignment: the assignment, its employee and its course.

    `course_due_at` is the course's deadline. `overdue` is true when the
    assignment is pending and its effective deadline (the assignment's
    `due_at`, otherwise `course_due_at`) is before the day the view was built for.
    """

    assignment: EmployeeCapacitation
    employee_name: str
    capacitation_name: str
    course_due_at: date | None
    overdue: bool


@dataclass(frozen=True)
class AssignmentFilter:
    """Filters of the assignment list.

    `scope` limits the sites of the assigned employees. `subsidiary_id` narrows
    it further. `overdue` is evaluated against `today`.
    """

    scope: Scope
    today: date
    subsidiary_id: int | None = None
    capacitation_id: int | None = None
    employee_id: int | None = None
    is_pending: bool | None = None
    overdue: bool | None = None
