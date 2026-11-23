from dataclasses import dataclass

from src.application.errors import InvalidCommandError
from src.domain.models.session import Session


@dataclass(frozen=True)
class AssignCapacitationCommand:
    """Session of the caller, plus the capacitation to require and the employee it is required of.

    `capacitation_id` and `employee_id` must be positive integers.
    """

    session: Session
    capacitation_id: int
    employee_id: int

    def __post_init__(self) -> None:
        if not isinstance(self.session, Session):
            raise InvalidCommandError("session is required")
        if not _is_id(self.capacitation_id):
            raise InvalidCommandError("capacitation_id must be a positive integer")
        if not _is_id(self.employee_id):
            raise InvalidCommandError("employee_id must be a positive integer")


def _is_id(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0
