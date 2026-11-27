from dataclasses import dataclass
from src.application.errors import InvalidCommandError
from src.domain.models.principal import Principal


@dataclass(frozen=True)
class GetCapacitationCommand:
    """The course to read, plus the caller doing it."""

    principal: Principal
    capacitation_id: int

    def __post_init__(self) -> None:
        if not isinstance(self.principal, Principal):
            raise InvalidCommandError("principal is required")
        if (
            not isinstance(self.capacitation_id, int)
            or isinstance(self.capacitation_id, bool)
            or self.capacitation_id <= 0
        ):
            raise InvalidCommandError("capacitation_id must be a positive integer")
