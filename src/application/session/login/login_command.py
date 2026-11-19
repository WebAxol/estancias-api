from dataclasses import dataclass, field

from src.application.errors import InvalidCommandError


@dataclass(frozen=True)
class LoginCommand:
    """Credentials supplied by the actor. Email is used as given (no trimming or lowercasing)."""

    email: str
    password: str = field(repr=False)

    def __post_init__(self) -> None:
        if not isinstance(self.email, str) or "@" not in self.email:
            raise InvalidCommandError("email is not valid")
        if not isinstance(self.password, str) or not self.password:
            raise InvalidCommandError("password must not be empty")
