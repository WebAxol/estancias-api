from dataclasses import dataclass
from datetime import date, datetime
from src.application.errors import InvalidCommandError
from src.domain.models.attendance_entry import AttendanceStatus
from src.domain.models.paging import Page
from src.domain.models.principal import Principal

MAX_RANGE_DAYS = 92


@dataclass(frozen=True)
class AttendanceHistoryCommand:
    """Filters of the attendance history, plus the caller asking.

    `date_from` and `date_to` are work dates, both included, at most
    `MAX_RANGE_DAYS` days apart. `subsidiary_id` and `room_id` narrow the list
    inside the caller's scope. `limit` and `offset` are checked when the page is built.
    """

    principal: Principal
    date_from: date
    date_to: date
    employee_id: int | None = None
    status: AttendanceStatus | None = None
    room_id: int | None = None
    subsidiary_id: int | None = None
    limit: int = 200
    offset: int = 0

    def __post_init__(self) -> None:
        if not isinstance(self.principal, Principal):
            raise InvalidCommandError("principal is required")
        for name in ("date_from", "date_to"):
            value = getattr(self, name)
            if not isinstance(value, date) or isinstance(value, datetime):
                raise InvalidCommandError(f"{name} is required and must be a date")
        if self.date_to < self.date_from:
            raise InvalidCommandError("date_to must not be before date_from")
        if (self.date_to - self.date_from).days > MAX_RANGE_DAYS:
            raise InvalidCommandError(
                f"the range must be at most {MAX_RANGE_DAYS} days"
            )
        for name in ("employee_id", "room_id", "subsidiary_id"):
            value = getattr(self, name)
            if value is not None and (
                not isinstance(value, int) or isinstance(value, bool) or value < 1
            ):
                raise InvalidCommandError(f"{name} must be a positive integer")
        if self.status is not None and not isinstance(self.status, AttendanceStatus):
            raise InvalidCommandError("status is not a valid attendance status")
        Page(limit=self.limit, offset=self.offset)

    @property
    def page(self) -> Page:
        return Page(limit=self.limit, offset=self.offset)
