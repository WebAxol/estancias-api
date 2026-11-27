from dataclasses import dataclass
from src.application.errors import InvalidCommandError
from src.domain.models.principal import Principal
@dataclass(frozen=True)
class ReadMyScheduleCommand:
    """The caller reads their own schedule."""
    principal: Principal
    def __post_init__(self) -> None:
        if not isinstance(self.principal, Principal):
            raise InvalidCommandError("principal is required")
