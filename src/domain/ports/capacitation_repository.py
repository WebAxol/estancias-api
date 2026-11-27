from abc import ABC, abstractmethod

from src.domain.models.access import Scope
from src.domain.models.capacitation import Capacitation
from src.domain.models.capacitation_view import CapacitationView


class CapacitationRepository(ABC):
    @abstractmethod
    def save(self, capacitation: Capacitation) -> Capacitation:
        """Persist a new capacitation and return it with its generated `id` and
        `subsidiary_id` set."""

    @abstractmethod
    def find_by_id(self, capacitation_id: int) -> Capacitation | None:
        """Return the capacitation with this id, or None when it does not exist."""

    @abstractmethod
    def list(self, scope: Scope) -> list[CapacitationView]:
        """Return the courses inside the scope ordered by id, each with its creator's name.

        `scope.subsidiary_id` None means all sites. A site scope returns that
        site's courses, plus the Foundation-wide ones (site 0) when
        `scope.include_foundation` is set.
        """
