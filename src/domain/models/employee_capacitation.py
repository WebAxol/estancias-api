from dataclasses import dataclass
from datetime import date, datetime

from src.domain.errors import InvalidCapacitationError
from src.domain.models.employee import RecordMetadata


@dataclass(frozen=True)
class EmployeeCapacitation:
    """A capacitation required of an employee (`EmployeeCapacitation` table).

    A new assignment is pending. `accredited_at` and `expires_at` are None
    until the employee accredits it. `metadata` is the audit trail: who
    assigned it and when. `id` is None until the assignment is persisted.
    `due_at` is an optional deadline that overrides the course's.
    """

    employee_id: int
    capacitation_id: int
    metadata: RecordMetadata
    is_pending: bool = True
    accredited_at: datetime | None = None
    expires_at: datetime | None = None
    id: int | None = None
    due_at: date | None = None

    def __post_init__(self) -> None:
        if self.is_pending and self.accredited_at is not None:
            raise InvalidCapacitationError("a pending assignment cannot be accredited")

    def overdue(self, today: date, course_due_at: date | None = None) -> bool:
        """True when the assignment is pending and its deadline is before `today`.

        The deadline is the assignment's `due_at`, otherwise `course_due_at`.
        """
        deadline = self.due_at if self.due_at is not None else course_due_at
        return self.is_pending and deadline is not None and deadline < today
