from dataclasses import dataclass
import datetime as dt

from src.application.errors import InvalidCommandError
from src.domain.models.principal import Principal


@dataclass(frozen=True)
class ListMyAttendanceCommand:
    """The caller reads their own entries for `date` (today when None)."""

    principal: Principal
    date: dt.date | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.principal, Principal):
            raise InvalidCommandError("principal is required")
        if self.date is not None and not isinstance(self.date, dt.date):
            raise InvalidCommandError("date must be a date")
