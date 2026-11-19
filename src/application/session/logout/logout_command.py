from dataclasses import dataclass

from src.application.errors import InvalidCommandError
from src.domain.models.session import Session


@dataclass(frozen=True)
class LogoutCommand:
    """The authenticated session to end. The controller builds it from the verified token."""

    session: Session

    def __post_init__(self) -> None:
        if not isinstance(self.session, Session):
            raise InvalidCommandError("session is required")
