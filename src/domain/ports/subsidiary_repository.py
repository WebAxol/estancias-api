from abc import ABC, abstractmethod

from src.domain.models.subsidiary import Room, Subsidiary


class SubsidiaryRepository(ABC):
    @abstractmethod
    def find_by_id(self, subsidiary_id: int) -> Subsidiary | None:
        """Return the site, or None when it does not exist."""

    @abstractmethod
    def find_room(self, room_id: int) -> Room | None:
        """Return the room, or None when it does not exist."""
