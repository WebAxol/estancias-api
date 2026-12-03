from dataclasses import dataclass

from src.domain.models.manager_summary import ManagerSummary


@dataclass(frozen=True)
class Subsidiary:
    id: int
    name: str
    timezone: str  # IANA name
    latitude: float | None = None  # decimal degrees, WGS 84
    longitude: float | None = None
    direction: str | None = None  # street address
    manager: ManagerSummary | None = None


@dataclass(frozen=True)
class Room:
    id: int
    subsidiary_id: int
    name: str
    required_personal: int = 0


@dataclass(frozen=True)
class RoomView:
    """A room with the number of active employees currently assigned to it."""

    room: Room
    assigned_count: int
