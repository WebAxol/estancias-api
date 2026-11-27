from dataclasses import dataclass
from src.application.errors import InvalidCommandError
from src.domain.models.paging import Page
from src.domain.models.principal import Principal
@dataclass(frozen=True)
class ListCoordinatorsCommand:
    """Optional site filter and page of the coordinator overview, plus the caller asking."""
    principal: Principal
    subsidiary_id: int | None = None
    limit: int = 200
    offset: int = 0
    def __post_init__(self) -> None:
        if not isinstance(self.principal, Principal):
            raise InvalidCommandError("principal is required")
        if self.subsidiary_id is not None and (
            not isinstance(self.subsidiary_id, int)
            or isinstance(self.subsidiary_id, bool)
            or self.subsidiary_id < 1
        ):
            raise InvalidCommandError("subsidiary_id must be a positive integer")
        Page(limit=self.limit, offset=self.offset)
    @property
    def page(self) -> Page:
        return Page(limit=self.limit, offset=self.offset)
