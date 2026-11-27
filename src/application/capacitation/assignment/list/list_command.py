from dataclasses import dataclass

from src.application.errors import InvalidCommandError
from src.domain.models.paging import Page
from src.domain.models.principal import Principal


@dataclass(frozen=True)
class ListAssignmentsCommand:
    """Filters of the assignment list, plus the caller asking.

    `subsidiary_id` narrows the list inside the caller's scope. `is_pending`
    and `overdue` are optional booleans. `limit` and `offset` are checked when
    the page is built.
    """

    principal: Principal
    subsidiary_id: int | None = None
    capacitation_id: int | None = None
    employee_id: int | None = None
    is_pending: bool | None = None
    overdue: bool | None = None
    limit: int = 200
    offset: int = 0

    def __post_init__(self) -> None:
        if not isinstance(self.principal, Principal):
            raise InvalidCommandError("principal is required")
        for name in ("subsidiary_id", "capacitation_id", "employee_id"):
            value = getattr(self, name)
            if value is not None and (
                not isinstance(value, int) or isinstance(value, bool) or value < 0
            ):
                raise InvalidCommandError(f"{name} must be a non-negative integer")
        for name in ("capacitation_id", "employee_id"):
            if getattr(self, name) == 0:
                raise InvalidCommandError(f"{name} must be a positive integer")
        for name in ("is_pending", "overdue"):
            value = getattr(self, name)
            if value is not None and not isinstance(value, bool):
                raise InvalidCommandError(f"{name} must be true or false")
        Page(limit=self.limit, offset=self.offset)

    @property
    def page(self) -> Page:
        return Page(limit=self.limit, offset=self.offset)
