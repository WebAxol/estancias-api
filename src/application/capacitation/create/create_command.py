from dataclasses import dataclass

from src.application.errors import InvalidCommandError
from src.domain.models.capacitation import DESCRIPTION_MAX_LENGTH, NAME_MAX_LENGTH
from src.domain.models.session import Session


@dataclass(frozen=True)
class CreateCapacitationCommand:
    """Data to create a capacitation, plus the session of the caller.

    `name` and `description` must not be blank and are limited to 100 and 255
    characters. Values are used as given (no trimming).
    """

    session: Session
    name: str
    description: str

    def __post_init__(self) -> None:
        if not isinstance(self.session, Session):
            raise InvalidCommandError("session is required")
        if not isinstance(self.name, str) or not self.name.strip():
            raise InvalidCommandError("name must not be empty")
        if len(self.name) > NAME_MAX_LENGTH:
            raise InvalidCommandError(
                f"name must have at most {NAME_MAX_LENGTH} characters"
            )
        if not isinstance(self.description, str) or not self.description.strip():
            raise InvalidCommandError("description must not be empty")
        if len(self.description) > DESCRIPTION_MAX_LENGTH:
            raise InvalidCommandError(
                f"description must have at most {DESCRIPTION_MAX_LENGTH} characters"
            )
