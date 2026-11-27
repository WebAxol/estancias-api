from dataclasses import dataclass
from src.application.errors import InvalidCommandError
from src.domain.models.catalog import CatalogKind
from src.domain.models.principal import Principal
@dataclass(frozen=True)
class ListCatalogCommand:
    """An authenticated caller reading one reference list."""
    principal: Principal
    kind: CatalogKind
    def __post_init__(self) -> None:
        if not isinstance(self.principal, Principal):
            raise InvalidCommandError("principal is required")
        if not isinstance(self.kind, CatalogKind):
            raise InvalidCommandError("kind must be a catalog kind")
