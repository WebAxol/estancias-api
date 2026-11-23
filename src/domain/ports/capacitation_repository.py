from abc import ABC, abstractmethod

from src.domain.models.capacitation import Capacitation


class CapacitationRepository(ABC):
    @abstractmethod
    def save(self, capacitation: Capacitation) -> Capacitation:
        """Persist a new capacitation and return it with its generated `id` set."""
