from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from src.application.errors import InvalidCommandError
from src.domain.models.principal import Principal


@dataclass(frozen=True)
class ArriveSelfCommand:
    """The caller registers their own arrival.

    `occurred_at` is the device time (timezone-aware) and defaults to the server
    time. `client_uuid` makes the request idempotent.
    """

    principal: Principal
    occurred_at: datetime | None = None
    client_uuid: UUID | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.principal, Principal):
            raise InvalidCommandError("principal is required")
        if self.occurred_at is not None and (
            not isinstance(self.occurred_at, datetime) or self.occurred_at.tzinfo is None
        ):
            raise InvalidCommandError("occurred_at must be a datetime with time zone")
        if self.client_uuid is not None and not isinstance(self.client_uuid, UUID):
            raise InvalidCommandError("client_uuid must be a UUID")
