from dataclasses import dataclass

from src.application.errors import InvalidCommandError
from src.domain.models.principal import Principal


@dataclass(frozen=True)
class UpdateRoomCommand:
    """New values for a room and the caller changing them.

    At least one of `name` and `required_personal` is required. The site of a room
    cannot be changed.
    """

    principal: Principal
    room_id: int
    name: str | None = None
    required_personal: int | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.principal, Principal):
            raise InvalidCommandError("principal is required")
        if (
            not isinstance(self.room_id, int)
            or isinstance(self.room_id, bool)
            or self.room_id <= 0
        ):
            raise InvalidCommandError("room_id must be a positive integer")
        if self.name is None and self.required_personal is None:
            raise InvalidCommandError("at least one field to update is required")
        if self.name is not None and (not isinstance(self.name, str) or not self.name.strip()):
            raise InvalidCommandError("name must not be empty")
        if self.required_personal is not None and (
            not isinstance(self.required_personal, int)
            or isinstance(self.required_personal, bool)
            or self.required_personal < 0
        ):
            raise InvalidCommandError("required_personal must be an integer of 0 or more")
