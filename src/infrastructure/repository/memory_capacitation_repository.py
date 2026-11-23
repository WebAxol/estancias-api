from dataclasses import replace
from threading import Lock

from src.domain.models.capacitation import Capacitation
from src.domain.ports.capacitation_repository import CapacitationRepository


class MemoryCapacitationRepository(CapacitationRepository):
    """Process-local storage. Data is lost on restart."""

    def __init__(self) -> None:
        self._items: list[Capacitation] = []
        self._next_id = 1
        self._lock = Lock()

    def save(self, capacitation: Capacitation) -> Capacitation:
        with self._lock:
            stored = replace(capacitation, id=self._next_id)
            self._next_id += 1
            self._items.append(stored)
            return stored

    def find_by_id(self, capacitation_id: int) -> Capacitation | None:
        with self._lock:
            return next((c for c in self._items if c.id == capacitation_id), None)

    def list_all(self) -> list[Capacitation]:
        with self._lock:
            return list(self._items)
