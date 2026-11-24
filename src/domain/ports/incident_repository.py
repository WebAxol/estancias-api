from abc import ABC, abstractmethod

from src.domain.models.incident import Incident


class IncidentRepository(ABC):
    @abstractmethod
    def save(self, incident: Incident) -> Incident:
        """Persist a new incident with its implicated employees and return it with its generated `id` set."""

    @abstractmethod
    def list_by_subsidiary(self, subsidiary_id: int) -> list[Incident]:
        """Return every incident registered by an employee of the subsidiary, oldest first, or an empty list when there are none."""
