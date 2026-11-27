from dataclasses import dataclass

from src.application.errors import InvalidCommandError
from src.domain.models.principal import Principal


def _is_id(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


@dataclass(frozen=True)
class CreateRoomCommand:
    """A new room and the caller creating it.

    `subsidiary_id` is optional: without it the room goes to the caller's site.
    """

    principal: Principal
    name: str
    required_personal: int
    subsidiary_id: int | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.principal, Principal):
            raise InvalidCommandError("principal is required")
        if not isinstance(self.name, str) or not self.name.strip():
            raise InvalidCommandError("name must not be empty")
        if (
            not isinstance(self.required_personal, int)
            or isinstance(self.required_personal, bool)
            or self.required_personal < 0
        ):
            raise InvalidCommandError("required_personal must be an integer of 0 or more")
        if self.subsidiary_id is not None and not _is_id(self.subsidiary_id):
            raise InvalidCommandError("subsidiary_id must be a positive integer")
