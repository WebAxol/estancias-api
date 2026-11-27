from dataclasses import dataclass
from enum import Enum
class CatalogKind(Enum):
    """Reference lists any authenticated caller may read."""
    ROLES = "roles"
    PERSONNEL_TYPES = "personnel_types"
    SCHEDULES = "schedules"
    INCIDENT_TYPES = "incident_types"
@dataclass(frozen=True)
class CatalogItem:
    id: int
    name: str
    description: str | None = None
