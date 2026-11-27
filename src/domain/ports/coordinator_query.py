from abc import ABC, abstractmethod
from src.domain.models.access import Scope
from src.domain.models.coordinator_summary import CoordinatorSummary
from src.domain.models.paging import Page, PageResult
class CoordinatorQuery(ABC):
    """Read model for the coordinator overview. Each call answers with one database statement."""
    @abstractmethod
    def list(self, scope: Scope, page: Page) -> PageResult[CoordinatorSummary]:
        """Return one page of active employees with the Coordinator role inside the
        scope, ordered by name and id, with their incident counts, and the total."""
