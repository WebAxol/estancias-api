from dataclasses import dataclass
from datetime import date

from src.domain.models.access import Scope
from src.domain.models.incident import Incident


@dataclass(frozen=True)
class IncidentView:
    """Read model of one incident row: the incident plus the names the list shows."""

    incident: Incident
    incident_type_name: str
    registered_by_name: str


@dataclass(frozen=True)
class IncidentFilter:
    """Filters of the incident list. `scope` limits the sites the caller may see.

    `date_from` and `date_to` are dates of `occurred_at` in the incident's site time
    zone, both included. `subsidiary_id` narrows the scope further.
    """

    scope: Scope
    subsidiary_id: int | None = None
    registered_by: int | None = None
    employee_id: int | None = None
    incident_type_id: int | None = None
    date_from: date | None = None
    date_to: date | None = None
