from abc import ABC, abstractmethod
from uuid import UUID


from src.domain.models.incident import Incident


class IncidentRepository(ABC):
    @abstractmethod
    def save(self, incident: Incident) -> Incident:
        """Persist a new incident with its implicated employees and return it with its generated `id` set.

        Raises ClientUuidConflictError when the `client_uuid` is already stored.
        """

    @abstractmethod
    def find_by_client_uuid(self, client_uuid: UUID) -> Incident | None:
        """Return the incident stored with this `client_uuid`, or None."""
