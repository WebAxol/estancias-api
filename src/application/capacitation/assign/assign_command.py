from dataclasses import dataclass
from datetime import date, datetime

from src.application.errors import InvalidCommandError
from src.domain.models.principal import Principal


@dataclass(frozen=True)
class AssignCapacitationCommand:
    """The caller, the capacitation to require and the employee it is required of.

    `capacitation_id` and `employee_id` must be positive integers. `due_at` is
    an optional deadline that overrides the course's.
    """

    principal: Principal
    capacitation_id: int
    employee_id: int
    due_at: date | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.principal, Principal):
            raise InvalidCommandError("principal is required")
        if not _is_id(self.capacitation_id):
            raise InvalidCommandError("capacitation_id must be a positive integer")
        if not _is_id(self.employee_id):
            raise InvalidCommandError("employee_id must be a positive integer")
        if self.due_at is not None and (
            not isinstance(self.due_at, date) or isinstance(self.due_at, datetime)
        ):
            raise InvalidCommandError("due_at must be a date")


def _is_id(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0
