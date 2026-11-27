from dataclasses import dataclass, field, replace
from datetime import date, datetime, time
from enum import Enum

from src.domain.errors import DomainError, InvalidEmployeeError, InvalidScheduleError


class DayOfWeek(Enum):
    """Values match the `day_of_week` enum in the database."""

    MONDAY = "Mo"
    TUESDAY = "Tu"
    WEDNESDAY = "We"
    THURSDAY = "Th"
    FRIDAY = "Fr"
    SATURDAY = "Sa"
    SUNDAY = "Su"


@dataclass(frozen=True)
class RecordMetadata:
    """Audit information shared by several entities (`RecordMetadata` table).

    `id` is None until the record is persisted.
    """

    created_by: int
    lastly_updated_by: int
    created_at: datetime
    lastly_updated_at: datetime
    active: bool = True
    id: int | None = None

    def __post_init__(self) -> None:
        if self.lastly_updated_at < self.created_at:
            raise DomainError(
                "lastly_updated_at must not be earlier than created_at"
            )


@dataclass(frozen=True)
class ScheduleDay:
    """Working hours for one day of the week."""

    day: DayOfWeek
    entry_time: time
    exit_time: time

    def __post_init__(self) -> None:
        if self.exit_time <= self.entry_time:
            raise InvalidScheduleError("exit_time must be later than entry_time")


@dataclass(frozen=True)
class Schedule:
    """Weekly schedule with at most one entry per day.

    `id` is None until the schedule is persisted.
    """

    name: str
    days: tuple[ScheduleDay, ...]
    metadata: RecordMetadata
    id: int | None = None

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise InvalidScheduleError("name must not be empty")
        days = [d.day for d in self.days]
        if len(days) != len(set(days)):
            raise InvalidScheduleError("schedule has more than one entry for a day")

    def for_day(self, day: DayOfWeek) -> ScheduleDay | None:
        """Return the hours for `day`, or None when the employee does not work that day."""
        return next((d for d in self.days if d.day == day), None)


@dataclass
class Employee:
    """A staff member of a subsidiary.

    `id` is None until the employee is persisted. `room_id` and `schedule_id`
    are None while the employee has no room or schedule assigned.
    """

    subsidiary_id: int
    role_id: int
    name: str
    email: str
    password_hash: str = field(repr=False)
    personnel_type_id: int = 0
    room_id: int | None = None
    schedule_id: int | None = None
    hired_at: date | None = None  # None = database default (today)
    terminated_at: date | None = None
    termination_reason: str | None = None
    id: int | None = None

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise InvalidEmployeeError("name must not be empty")
        if "@" not in self.email:
            raise InvalidEmployeeError("email is not valid")
        if not self.password_hash:
            raise InvalidEmployeeError("password_hash must not be empty")

        if self.terminated_at is not None and self.hired_at is not None \
                and self.terminated_at < self.hired_at:
            raise InvalidEmployeeError("terminated_at must not be earlier than hired_at")

    def terminate(self, on: date, reason: str) -> "Employee":
        """Return a copy terminated on `on`. Does not change this instance."""
        if self.terminated_at is not None:
            raise InvalidEmployeeError("employee is already terminated")
        if self.hired_at is not None and on < self.hired_at:
            raise InvalidEmployeeError("termination date must not be earlier than hired_at")
        return replace(self, terminated_at=on, termination_reason=reason)

    def reinstate(self) -> "Employee":
        """Return a copy with the termination cleared."""
        if self.terminated_at is None:
            raise InvalidEmployeeError("employee is not terminated")
        return replace(self, terminated_at=None, termination_reason=None)

    def assign_schedule(self, schedule_id: int) -> None:
        self.schedule_id = schedule_id

    def assign_room(self, room_id: int | None) -> None:
        self.room_id = room_id
