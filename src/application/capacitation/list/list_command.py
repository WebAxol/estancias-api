from dataclasses import dataclass
from src.application.errors import InvalidCommandError
from src.domain.models.principal import Principal


@dataclass(frozen=True)
class ListCapacitationsCommand:
    """The caller, and an optional site to narrow the list (0 = Foundation-wide)."""

    principal: Principal
    subsidiary_id: int | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.principal, Principal):
            raise InvalidCommandError("principal is required")
        if self.subsidiary_id is not None and (
            not isinstance(self.subsidiary_id, int)
            or isinstance(self.subsidiary_id, bool)
            or self.subsidiary_id < 0
        ):
            raise InvalidCommandError("subsidiary_id must be a non-negative integer")
