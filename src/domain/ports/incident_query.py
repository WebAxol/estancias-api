from abc import ABC, abstractmethod

from src.domain.models.incident_view import IncidentFilter, IncidentView
from src.domain.models.paging import Page, PageResult


class IncidentQuery(ABC):
    """Read model for incident lists."""

    @abstractmethod
    def list(self, filter: IncidentFilter, page: Page) -> PageResult[IncidentView]:
        """Return one page of incidents matching the filter, newest `occurred_at` first,
        and the total number of matches. Each incident carries the
        full data of all its employees."""
