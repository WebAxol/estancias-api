from dataclasses import dataclass, field

from src.application.errors import InvalidCommandError
from src.domain.models.session import Session


@dataclass(frozen=True)
class RegisterEmployeeCommand:
    """Data to register a new employee, plus the session of the operator doing it.

    `subsidiary_id` is optional. When None, the new employee inherits the
    subsidiary of the operator. Values are used as given (no trimming or lowercasing).
    """

    session: Session
    name: str
    email: str
    password: str = field(repr=False)
    role_id: int
    subsidiary_id: int | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.session, Session):
            raise InvalidCommandError("session is required")
        if not isinstance(self.name, str) or not self.name.strip():
            raise InvalidCommandError("name must not be empty")
        if not isinstance(self.email, str) or "@" not in self.email:
            raise InvalidCommandError("email is not valid")
        if not isinstance(self.password, str) or not self.password:
            raise InvalidCommandError("password must not be empty")
        if not _is_id(self.role_id):
            raise InvalidCommandError("role_id must be a positive integer")
        if self.subsidiary_id is not None and not _is_id(self.subsidiary_id):
            raise InvalidCommandError("subsidiary_id must be a positive integer")
        ...


def _is_id(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0
