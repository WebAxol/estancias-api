from dataclasses import dataclass


@dataclass(frozen=True)
class Subsidiary:
    id: int
    name: str
    timezone: str  # IANA name


@dataclass(frozen=True)
class Room:
    id: int
    subsidiary_id: int
    name: str
    required_personal: int = 0
