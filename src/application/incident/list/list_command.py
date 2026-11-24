from dataclasses import dataclass

from src.application.errors import InvalidCommandError
from src.domain.models.session import Session


@dataclass(frozen=True)
class ListIncidentsCommand:
    """Session of the caller. Lists the incidents of the caller's subsidiary, with no filters."""

    session: Session

    def __post_init__(self) -> None:
        if not isinstance(self.session, Session):
            raise InvalidCommandError("session is required")
