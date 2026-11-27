from dataclasses import dataclass
from datetime import date, datetime

from src.application.errors import InvalidCommandError
from src.domain.models.paging import Page
from src.domain.models.principal import Principal


@dataclass(frozen=True)
class ListIncidentsCommand:
    """Filters of the incident list, plus the caller asking.

    `date_from` and `date_to` are dates of `occurred_at` in the site's time zone,
    both included. `subsidiary_id` narrows the list inside the caller's scope.
    `limit` and `offset` are checked when the page is built.
    """

    principal: Principal
    subsidiary_id: int | None = None
    registered_by: int | None = None
    employee_id: int | None = None
    incident_type_id: int | None = None
    date_from: date | None = None
    date_to: date | None = None
    limit: int = 200
    offset: int = 0

    def __post_init__(self) -> None:
        if not isinstance(self.principal, Principal):
            raise InvalidCommandError("principal is required")
        for name in ("subsidiary_id", "registered_by", "employee_id", "incident_type_id"):
            value = getattr(self, name)
            if value is not None and (
                not isinstance(value, int) or isinstance(value, bool) or value < 1
            ):
                raise InvalidCommandError(f"{name} must be a positive integer")
        for name in ("date_from", "date_to"):
            value = getattr(self, name)
            if value is not None and (
                not isinstance(value, date) or isinstance(value, datetime)
            ):
                raise InvalidCommandError(f"{name} must be a date")
        if (
            self.date_from is not None
            and self.date_to is not None
            and self.date_to < self.date_from
        ):
            raise InvalidCommandError("date_to must not be before date_from")
        Page(limit=self.limit, offset=self.offset)

    @property
    def page(self) -> Page:
        return Page(limit=self.limit, offset=self.offset)
