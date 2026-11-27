from dataclasses import dataclass
from datetime import date

from src.application.errors import InvalidCommandError
from src.domain.models.principal import Principal


@dataclass(frozen=True)
class TerminateEmployeeCommand:
    """Command to terminate an employee.

    The caller must have write.employee.* and pass the authorization rules
    of section 3.4 (require_manageable). A Manager cannot terminate a Manager
    or a Director.
    """

    principal: Principal
    employee_id: int
    reason: str
    terminated_at: date | None = None  # None = today (database default)

    def __post_init__(self) -> None:
        if not isinstance(self.principal, Principal):
            raise InvalidCommandError("principal is required")
        if (
            not isinstance(self.employee_id, int)
            or isinstance(self.employee_id, bool)
            or self.employee_id <= 0
        ):
            raise InvalidCommandError("employee_id must be a positive integer")
        if not isinstance(self.reason, str) or not self.reason.strip():
            raise InvalidCommandError("reason must be a non-empty string")
        if self.reason and len(self.reason) > 255:
            raise InvalidCommandError("reason must be at most 255 characters")
        if self.terminated_at is not None and not isinstance(self.terminated_at, date):
            raise InvalidCommandError("terminated_at must be a date")
