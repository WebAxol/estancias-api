from dataclasses import dataclass

from src.domain.errors import InvalidCapacitationError
from src.domain.models.employee import RecordMetadata

NAME_MAX_LENGTH = 100
DESCRIPTION_MAX_LENGTH = 255


@dataclass(frozen=True)
class Capacitation:
    """A training course that employees can be enrolled in.

    `metadata` is the audit trail: who created it and when.
    `id` is None until the capacitation is persisted.
    """

    name: str
    description: str
    metadata: RecordMetadata
    id: int | None = None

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
