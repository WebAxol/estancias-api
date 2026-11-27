from collections.abc import Iterable
from datetime import date, datetime, time, timedelta

from src.domain.models.employee import ScheduleDay
from src.domain.models.attendance_entry import AttendanceStatus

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


def arrival_status(
    local: time, day: ScheduleDay | None, grace: timedelta
) -> tuple[AttendanceStatus, bool]:
    """Return `(status, schedule_missing)` for a self check-in at local time `local`.

    Without a schedule day the status is ON_TIME and `schedule_missing` is True.
    The status is LATE when `local` is after the entry time plus `grace`.
    """
    if day is None:
        return AttendanceStatus.ON_TIME, True
    limit = datetime.combine(date.min, day.entry_time) + grace
    if datetime.combine(date.min, local) > limit:
        return AttendanceStatus.LATE, False
    return AttendanceStatus.ON_TIME, False


def can_exit(existing: Iterable[AttendanceStatus]) -> bool:
    """True when there is an arrival that is not ABSENT and no EXITED entry yet."""
    statuses = list(existing)
    if AttendanceStatus.EXITED in statuses:
        return False
    return any(s in (AttendanceStatus.ON_TIME, AttendanceStatus.LATE) for s in statuses)
