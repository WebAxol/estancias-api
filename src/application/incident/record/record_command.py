from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from src.application.errors import InvalidCommandError
from src.domain.models.incident import MAX_DESCRIPTION_LENGTH
from src.domain.models.principal import Principal


@dataclass(frozen=True)
class RecordIncidentCommand:
    """Principal of the caller, the incident type, and the implicated employees.

    `incident_type_id` must be a positive integer. `employee_ids` must be a
    non-empty list or tuple of distinct positive integers. `description` is
    optional, at most 500 characters. `occurred_at` (timezone-aware, device
    time) defaults to the server time. `client_uuid` makes the request idempotent.
    """

    principal: Principal
    incident_type_id: int
    employee_ids: list[int] | tuple[int, ...]
    description: str | None = None
    occurred_at: datetime | None = None
    client_uuid: UUID | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.principal, Principal):
            raise InvalidCommandError("principal is required")
        if not _is_id(self.incident_type_id):
            raise InvalidCommandError("incident_type_id must be a positive integer")
        if not isinstance(self.employee_ids, (list, tuple)) or not self.employee_ids:
            raise InvalidCommandError("employee_ids must be a non-empty list")
        if not all(_is_id(employee_id) for employee_id in self.employee_ids):
            raise InvalidCommandError("employee_ids must contain only positive integers")
        if len(set(self.employee_ids)) != len(self.employee_ids):
            raise InvalidCommandError("employee_ids must not contain duplicates")
        if self.description is not None:
            if not isinstance(self.description, str):
                raise InvalidCommandError("description must be a string")
            if len(self.description) > MAX_DESCRIPTION_LENGTH:
                raise InvalidCommandError(
                    f"description must be at most {MAX_DESCRIPTION_LENGTH} characters"
                )
        if self.occurred_at is not None and (
            not isinstance(self.occurred_at, datetime) or self.occurred_at.tzinfo is None
        ):
            raise InvalidCommandError("occurred_at must be a datetime with time zone")
        if self.client_uuid is not None and not isinstance(self.client_uuid, UUID):
            raise InvalidCommandError("client_uuid must be a UUID")


def _is_id(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0
