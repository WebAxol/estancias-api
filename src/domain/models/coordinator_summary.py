from dataclasses import dataclass
from datetime import datetime
from src.domain.models.employee_view import EmployeeView
@dataclass(frozen=True)
class CoordinatorSummary:
    """Read model of one coordinator row of the overview.
    `incident_count` is the number of incidents the coordinator registered.
    `last_incident_at` is the newest `occurred_at` among them, or None without incidents.
    """
    employee: EmployeeView
    incident_count: int
    last_incident_at: datetime | None
