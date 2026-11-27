from dataclasses import dataclass
from datetime import date, datetime
from src.application.errors import InvalidCommandError
from src.domain.models.capacitation import DESCRIPTION_MAX_LENGTH, NAME_MAX_LENGTH
from src.domain.models.principal import Principal


@dataclass(frozen=True)
class CreateCapacitationCommand:
    """Data to create a capacitation, plus the principal of the caller.

    `name` and `description` must not be blank and are limited to 100 and 255
    characters. Values are used as given (no trimming). `starts_at` and
    `due_at` are optional dates, and `due_at` must not be before `starts_at`.
    `subsidiary_id` is optional: 0 means Foundation-wide, and None lets the
    use case choose from the caller's permissions.
    """

    principal: Principal
    name: str
    description: str
    starts_at: date | None = None
    due_at: date | None = None
    subsidiary_id: int | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.principal, Principal):
            raise InvalidCommandError("principal is required")
        if not isinstance(self.name, str) or not self.name.strip():
            raise InvalidCommandError("name must not be empty")
        if len(self.name) > NAME_MAX_LENGTH:
            raise InvalidCommandError(
                f"name must have at most {NAME_MAX_LENGTH} characters"
            )
        if not isinstance(self.description, str) or not self.description.strip():
            raise InvalidCommandError("description must not be empty")
        if len(self.description) > DESCRIPTION_MAX_LENGTH:
            raise InvalidCommandError(
                f"description must have at most {DESCRIPTION_MAX_LENGTH} characters"
            )
        for field in ("starts_at", "due_at"):
            value = getattr(self, field)
            if value is not None and (
                not isinstance(value, date) or isinstance(value, datetime)
            ):
                raise InvalidCommandError(f"{field} must be a date")
        if (
            self.starts_at is not None
            and self.due_at is not None
            and self.due_at < self.starts_at
        ):
            raise InvalidCommandError("due_at must not be before starts_at")
        if self.subsidiary_id is not None and (
            not isinstance(self.subsidiary_id, int)
            or isinstance(self.subsidiary_id, bool)
            or self.subsidiary_id < 0
        ):
            raise InvalidCommandError("subsidiary_id must be a non-negative integer")
