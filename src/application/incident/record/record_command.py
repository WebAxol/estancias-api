from dataclasses import dataclass

from src.application.errors import InvalidCommandError
from src.domain.models.session import Session


@dataclass(frozen=True)
class RecordIncidentCommand:
    """Session of the caller, the incident type, and the implicated employees.

    `incident_type_id` must be a positive integer. `employee_ids` must be a
    non-empty list or tuple of distinct positive integers.
    """

    session: Session
    incident_type_id: int
    employee_ids: list[int] | tuple[int, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.session, Session):
            raise InvalidCommandError("session is required")
        if not _is_id(self.incident_type_id):
            raise InvalidCommandError("incident_type_id must be a positive integer")
        if not isinstance(self.employee_ids, (list, tuple)) or not self.employee_ids:
            raise InvalidCommandError("employee_ids must be a non-empty list")
        if not all(_is_id(employee_id) for employee_id in self.employee_ids):
            raise InvalidCommandError("employee_ids must contain only positive integers")
        if len(set(self.employee_ids)) != len(self.employee_ids):
            raise InvalidCommandError("employee_ids must not contain duplicates")


def _is_id(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0
