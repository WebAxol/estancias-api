from dataclasses import dataclass, field
from datetime import date

from src.application.errors import InvalidCommandError
from src.domain.models.principal import Principal


@dataclass(frozen=True)
class RegisterEmployeeCommand:
    """Data to register a new employee, plus the caller doing it.

    `subsidiary_id` is optional. When None, the new employee joins the caller's
    site. Values are used as given (no trimming or lowercasing).
    """

    principal: Principal
    name: str
    email: str
    password: str = field(repr=False)
    role_id: int
    personnel_type_id: int
    room_id: int | None = None
    schedule_id: int | None = None
    subsidiary_id: int | None = None
    hired_at: date | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.principal, Principal):
            raise InvalidCommandError("principal is required")
        if not isinstance(self.name, str) or not self.name.strip():
            raise InvalidCommandError("name must not be empty")
        if not isinstance(self.email, str) or "@" not in self.email:
            raise InvalidCommandError("email is not valid")
        if not isinstance(self.password, str) or not self.password:
            raise InvalidCommandError("password must not be empty")
        if not _is_id(self.role_id):
            raise InvalidCommandError("role_id must be a positive integer")
        if not _is_id(self.personnel_type_id):
            raise InvalidCommandError("personnel_type_id must be a positive integer")
        for name in ("room_id", "schedule_id", "subsidiary_id"):
            value = getattr(self, name)
            if value is not None and not _is_id(value):
                raise InvalidCommandError(f"{name} must be a positive integer")
        if self.hired_at is not None and not isinstance(self.hired_at, date):
            raise InvalidCommandError("hired_at must be a date (YYYY-MM-DD)")


def _is_id(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0
