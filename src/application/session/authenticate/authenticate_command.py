from dataclasses import dataclass, field

from src.application.errors import InvalidCommandError


@dataclass(frozen=True)
class AuthenticateCommand:
    """The raw access token of a request. The controller extracts it from the header."""

    access_token: str = field(repr=False)

    def __post_init__(self) -> None:
        if not isinstance(self.access_token, str) or not self.access_token:
            raise InvalidCommandError("access_token must not be empty")
