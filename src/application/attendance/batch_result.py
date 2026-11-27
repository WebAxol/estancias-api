from dataclasses import dataclass

from src.domain.models.attendance_entry import AttendanceEntry


@dataclass(frozen=True)
class BatchResult:
    """The entries of a group request, in request order.

    `duplicates` holds the ids of the employees whose `client_uuid` was already
    stored, so nothing new was created for them.
    """

    entries: tuple[AttendanceEntry, ...]
    duplicates: frozenset[int]

    @property
    def created(self) -> bool:
        """True when at least one entry is new."""
        return len(self.duplicates) < len(self.entries)
