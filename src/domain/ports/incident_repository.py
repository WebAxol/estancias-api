from abc import ABC, abstractmethod

from src.domain.models.incident import Incident


class IncidentRepository(ABC):
    @abstractmethod
    def save(self, incident: Incident) -> Incident:
        """Persist a new incident with its implicated employees and return it with its generated `id` set."""
