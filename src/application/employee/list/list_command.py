from dataclasses import dataclass

from src.application.errors import InvalidCommandError
from src.domain.models.session import Session


@dataclass(frozen=True)
class ListEmployeesCommand:
    """Session of the caller, plus an optional subsidiary filter.

    `subsidiary_id` is optional. When None, the list is for the caller's own
    subsidiary.
    """

    session: Session
    subsidiary_id: int | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.session, Session):
            raise InvalidCommandError("session is required")
        if self.subsidiary_id is not None and not _is_id(self.subsidiary_id):
            raise InvalidCommandError("subsidiary_id must be a positive integer")


def _is_id(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0
