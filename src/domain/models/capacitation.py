from dataclasses import dataclass
from datetime import date

from src.domain.errors import InvalidCapacitationError
from src.domain.models.employee import RecordMetadata

NAME_MAX_LENGTH = 100
DESCRIPTION_MAX_LENGTH = 255


@dataclass(frozen=True)
class Capacitation:
    """A training course that employees can be enrolled in.

    `metadata` is the audit trail: who created it and when.
    `id` is None until the capacitation is persisted.
    `subsidiary_id` is the site the course belongs to (0 = Foundation-wide).
    None means "the creator's site": the database fills it on insert.
    `starts_at` and `due_at` are optional; `due_at` is never before `starts_at`.
    """

    name: str
    description: str
    metadata: RecordMetadata
    id: int | None = None
    subsidiary_id: int | None = None
    starts_at: date | None = None
    due_at: date | None = None

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise InvalidCapacitationError("name must not be empty")
        if len(self.name) > NAME_MAX_LENGTH:
            raise InvalidCapacitationError(
                f"name must have at most {NAME_MAX_LENGTH} characters"
            )
        if not self.description.strip():
            raise InvalidCapacitationError("description must not be empty")
        if len(self.description) > DESCRIPTION_MAX_LENGTH:
            raise InvalidCapacitationError(
                f"description must have at most {DESCRIPTION_MAX_LENGTH} characters"
            )
        if (
            self.starts_at is not None
            and self.due_at is not None
            and self.due_at < self.starts_at
        ):
            raise InvalidCapacitationError("due_at must not be before starts_at")
