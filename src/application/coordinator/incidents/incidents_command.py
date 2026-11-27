from dataclasses import dataclass
from src.application.errors import InvalidCommandError
from src.domain.models.paging import Page
from src.domain.models.principal import Principal
@dataclass(frozen=True)
class CoordinatorIncidentsCommand:
    """The coordinator whose incidents are read, a page, and the caller asking."""
    principal: Principal
    coordinator_id: int
    limit: int = 200
    offset: int = 0
    def __post_init__(self) -> None:
        if not isinstance(self.principal, Principal):
            raise InvalidCommandError("principal is required")
        if (
            not isinstance(self.coordinator_id, int)
            or isinstance(self.coordinator_id, bool)
            or self.coordinator_id < 1
        ):
            raise InvalidCommandError("coordinator_id must be a positive integer")
        Page(limit=self.limit, offset=self.offset)
    @property
    def page(self) -> Page:
        return Page(limit=self.limit, offset=self.offset)
