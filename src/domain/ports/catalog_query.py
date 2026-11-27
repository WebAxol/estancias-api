from abc import ABC, abstractmethod
from src.domain.models.catalog import CatalogItem, CatalogKind
class CatalogQuery(ABC):
    @abstractmethod
    def list(self, kind: CatalogKind) -> list[CatalogItem]:
        """Return the items of a reference list ordered by id.
        Supports ROLES (the four assignable roles, without the Null role) and
        PERSONNEL_TYPES. Schedules come from `ScheduleRepository`."""
