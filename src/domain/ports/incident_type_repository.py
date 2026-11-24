from abc import ABC, abstractmethod

from src.domain.models.incident_type import IncidentType


class IncidentTypeRepository(ABC):
    @abstractmethod
    def find_by_id(self, incident_type_id: int) -> IncidentType | None:
        """Return the incident type with this id, or None when it does not exist."""
