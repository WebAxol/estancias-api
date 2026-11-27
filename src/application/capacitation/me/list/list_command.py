from dataclasses import dataclass

from src.application.errors import InvalidCommandError
from src.domain.models.principal import Principal


@dataclass(frozen=True)
class ListMyAssignmentsCommand:
    """The caller reads their own assignments. Only pending ones unless `pending` is False."""

    principal: Principal
    pending: bool = True

    def __post_init__(self) -> None:
        if not isinstance(self.principal, Principal):
            raise InvalidCommandError("principal is required")
        if not isinstance(self.pending, bool):
            raise InvalidCommandError("pending must be true or false")
