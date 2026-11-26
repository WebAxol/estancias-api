from dataclasses import dataclass
from src.application.errors import InvalidCommandError
from src.domain.models.principal import Principal


@dataclass(frozen=True)
class GetEmployeeCommand:
    """The employee to read, plus the caller doing it."""

    principal: Principal
    employee_id: int

    def __post_init__(self) -> None:
        if not isinstance(self.principal, Principal):
            raise InvalidCommandError("principal is required")
        if (
            not isinstance(self.employee_id, int)
            or isinstance(self.employee_id, bool)
            or self.employee_id <= 0
        ):
            raise InvalidCommandError("employee_id must be a positive integer")
