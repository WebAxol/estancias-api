from dataclasses import dataclass

from src.application.errors import InvalidCommandError
from src.domain.models.principal import Principal


@dataclass(frozen=True)
class GetMyAssignmentCommand:
    """The caller reads one of their own assignments."""

    principal: Principal
    assignment_id: int

    def __post_init__(self) -> None:
        if not isinstance(self.principal, Principal):
            raise InvalidCommandError("principal is required")
        if (
            not isinstance(self.assignment_id, int)
            or isinstance(self.assignment_id, bool)
            or self.assignment_id <= 0
        ):
            raise InvalidCommandError("assignment_id must be a positive integer")
