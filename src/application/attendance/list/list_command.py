from dataclasses import dataclass

from src.application.errors import InvalidCommandError
from src.domain.models.session import Session


@dataclass(frozen=True)
class ListAttendanceCommand:
    """Session of the caller. The list is always for the caller's room, today."""

    session: Session

    def __post_init__(self) -> None:
        if not isinstance(self.session, Session):
            raise InvalidCommandError("session is required")
