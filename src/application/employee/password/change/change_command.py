from dataclasses import dataclass, field
from src.application.errors import InvalidCommandError
from src.domain.models.principal import Principal
MIN_PASSWORD_LENGTH = 8
@dataclass(frozen=True)
class ChangePasswordCommand:
    """The caller changing their own password. Passwords are kept out of repr."""
    principal: Principal
    current_password: str = field(repr=False)
    new_password: str = field(repr=False)
    def __post_init__(self) -> None:
        if not isinstance(self.principal, Principal):
            raise InvalidCommandError("principal is required")
        if not isinstance(self.current_password, str) or not self.current_password:
            raise InvalidCommandError("current_password must not be empty")
        if (
            not isinstance(self.new_password, str)
            or len(self.new_password) < MIN_PASSWORD_LENGTH
        ):
            raise InvalidCommandError(
                f"new_password must have at least {MIN_PASSWORD_LENGTH} characters"
            )
