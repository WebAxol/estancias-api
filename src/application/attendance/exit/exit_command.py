from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from src.application.errors import InvalidCommandError
from src.domain.models.principal import Principal


@dataclass(frozen=True)
class ExitItem:
    """The exit of one employee. `client_uuid` makes the item idempotent."""

    employee_id: int
    client_uuid: UUID | None = None


@dataclass(frozen=True)
class ExitAttendanceCommand:
    """A Coordinator or Manager registers the exit of several employees.

    `occurred_at` (timezone-aware) defaults to the server time and applies to
    every item. `items` must not be empty or repeat an employee.
    """

    principal: Principal
    items: tuple[ExitItem, ...]
    occurred_at: datetime | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.principal, Principal):
            raise InvalidCommandError("principal is required")
        if not isinstance(self.items, tuple) or not self.items:
            raise InvalidCommandError("employee_ids must not be empty")
        if self.occurred_at is not None and (
            not isinstance(self.occurred_at, datetime) or self.occurred_at.tzinfo is None
        ):
            raise InvalidCommandError("occurred_at must be a datetime with time zone")
        seen: set[int] = set()
        for item in self.items:
            if not isinstance(item, ExitItem):
                raise InvalidCommandError("items must contain exit items")
            if (
                not isinstance(item.employee_id, int)
                or isinstance(item.employee_id, bool)
                or item.employee_id <= 0
            ):
                raise InvalidCommandError("employee_id must be a positive integer")
            if item.client_uuid is not None and not isinstance(item.client_uuid, UUID):
                raise InvalidCommandError("client_uuid must be a UUID")
            if item.employee_id in seen:
                raise InvalidCommandError("employee_id must not be repeated")
            seen.add(item.employee_id)
