from __future__ import annotations

from abc import ABC, abstractmethod

from src.domain.models.access import Scope
from src.domain.models.subsidiary import Room, RoomView, Subsidiary


class SubsidiaryRepository(ABC):
    @abstractmethod
    def find_by_id(self, subsidiary_id: int) -> Subsidiary | None:
        """Return the site, or None when it does not exist."""

    @abstractmethod
    def list(self, scope: Scope) -> list[Subsidiary]:
        """Return the sites inside the scope ordered by id. Site 0 (Null) is never returned."""

    @abstractmethod
    def find_room(self, room_id: int) -> Room | None:
        """Return the room, or None when it does not exist."""

    @abstractmethod
    def list_rooms(self, scope: Scope) -> list[RoomView]:
        """Return the rooms inside the scope ordered by id, each with its count of active
        assigned employees. Room 0 (Null) is never returned."""

    @abstractmethod
    def save_room(self, room: Room, actor_id: int | None) -> Room:
        """Insert the room (its id is ignored) and return it with the generated id.
        Raises RoomNameTakenError when the site already has a room with this name."""

    @abstractmethod
    def update_room(self, room: Room, actor_id: int | None) -> None:
        """Update name and required personnel of the room.
        Raises RoomNameTakenError when the site already has a room with this name."""
