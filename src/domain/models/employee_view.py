from dataclasses import dataclass
from datetime import date, datetime


@dataclass(frozen=True)
class EmployeeSessionState:
    """Current state of an employee, used to confirm a session against the database.

    `last_change_at` is the time of the newest `EmployeeChange` row, or None when the
    employee has no change history.
    """

    room_id: int | None
    subsidiary_id: int | None
    terminated_at: date | None
    last_change_at: datetime | None
