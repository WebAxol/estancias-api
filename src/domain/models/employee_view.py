from dataclasses import dataclass
from datetime import date, datetime

from src.domain.models.access import Scope
from src.domain.models.employee import Employee
from src.domain.models.role_name import RoleName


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


@dataclass(frozen=True)
class EmployeeView:
    """Read model for every employee response (never carries the password hash)."""

    employee: Employee
    role_name: RoleName
    role_alias: str | None
    personnel_type_name: str

    @property
    def subsidiary_id(self) -> int:
        """Delegate to employee.subsidiary_id for protocol compliance."""
        return self.employee.subsidiary_id


@dataclass(frozen=True)
class EmployeeFilter:
    """Filters of an employee listing. `scope` limits the sites the caller may see.
    `active=True` hides terminated employees, `False` shows only them, None shows both.
    """
    scope: Scope
    room_id: int | None = None
    personnel_type_id: int | None = None
    role_id: int | None = None
    active: bool | None = True
