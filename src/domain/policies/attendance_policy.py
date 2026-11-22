from collections.abc import Iterable

from src.domain.models.employee_attendance import AttendanceStatus

# Statuses a user can be marked with when attendance is taken. EXITED is
# reserved for the end of the journey and is recorded by another operation.
RECORDABLE_STATUSES = frozenset(
    {AttendanceStatus.ON_TIME, AttendanceStatus.LATE, AttendanceStatus.ABSENT}
)


def can_record_status(status: AttendanceStatus) -> bool:
    return status in RECORDABLE_STATUSES


def blocks_new_record(existing: Iterable[AttendanceStatus]) -> bool:
    """Return True when the employee already has an entry that prevents another one that day.

    An employee may have at most one non-EXITED entry per day. EXITED entries
    never count against that limit.
    """
    return any(status is not AttendanceStatus.EXITED for status in existing)
