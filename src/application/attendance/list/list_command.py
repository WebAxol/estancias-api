import datetime as dt
from dataclasses import dataclass

from src.application.errors import InvalidCommandError
from src.domain.models.principal import Principal


@dataclass(frozen=True)
class ListAttendanceCommand:
    """Employees with their entries for `date` (today in each site's zone when None).

    `subsidiary_id` and `room_id` narrow the list inside the caller's scope.
    """

    principal: Principal
    date: dt.date | None = None
    subsidiary_id: int | None = None
    room_id: int | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.principal, Principal):
            raise InvalidCommandError("principal is required")
        if self.date is not None and (
            not isinstance(self.date, dt.date) or isinstance(self.date, dt.datetime)
        ):
            raise InvalidCommandError("date must be a date")
        for name in ("subsidiary_id", "room_id"):
            value = getattr(self, name)
            if value is not None and (
                not isinstance(value, int) or isinstance(value, bool) or value < 1
            ):
                raise InvalidCommandError(f"{name} must be a positive integer")
