import pytest

from src.domain.models.attendance_entry import AttendanceStatus as S
from src.domain.policies.attendance_policy import blocks_new_record, can_record_status


@pytest.mark.parametrize("status", [S.ON_TIME, S.LATE, S.ABSENT])
def test_recordable_statuses(status):
    assert can_record_status(status)


def test_exited_is_not_recordable():
    assert not can_record_status(S.EXITED)


@pytest.mark.parametrize("existing", [[S.ON_TIME], [S.LATE], [S.ABSENT], [S.EXITED, S.ON_TIME]])
def test_non_exited_entry_blocks(existing):
    assert blocks_new_record(existing)


@pytest.mark.parametrize("existing", [[], [S.EXITED]])
def test_no_entry_or_only_exited_does_not_block(existing):
    assert not blocks_new_record(existing)


from datetime import datetime, time, timedelta, timezone

from src.domain.errors import InvalidAttendanceError
from src.domain.models.coverage import RoomCoverage, SiteCoverage
from src.domain.models.employee import DayOfWeek, ScheduleDay
from src.domain.policies import sync_window, work_calendar
from src.domain.policies.attendance_policy import arrival_status, can_exit
from tests.fakes import make_attendance

GRACE = timedelta(minutes=10)
DAY = ScheduleDay(DayOfWeek.MONDAY, time(8, 0), time(16, 0))


@pytest.mark.parametrize(
    "local,expected",
    [(time(7, 0), S.ON_TIME), (time(8, 10), S.ON_TIME), (time(8, 11), S.LATE)],
)
def test_arrival_status_uses_grace(local, expected):
    assert arrival_status(local, DAY, GRACE) == (expected, False)


def test_arrival_without_schedule_is_on_time_and_flagged():
    assert arrival_status(time(23, 0), None, GRACE) == (S.ON_TIME, True)


@pytest.mark.parametrize(
    "existing,expected",
    [([], False), ([S.ABSENT], False), ([S.ON_TIME], True), ([S.LATE], True),
     ([S.ON_TIME, S.EXITED], False)],
)
def test_can_exit(existing, expected):
    assert can_exit(existing) is expected


def test_work_date_uses_site_zone():
    moment = datetime(2026, 3, 2, 3, 30, tzinfo=timezone.utc)  # Mar 1, 21:30 in Mexico City
    assert work_calendar.work_date(moment, "America/Mexico_City").isoformat() == "2026-03-01"
    assert work_calendar.local_time(moment, "America/Mexico_City") == time(21, 30)
    assert work_calendar.today(moment, "UTC").isoformat() == "2026-03-02"


def test_sync_window_bounds():
    now = datetime(2026, 3, 10, 12, 0, tzinfo=timezone.utc)
    assert sync_window.accepts_occurred_at(now - timedelta(days=7), now)
    assert not sync_window.accepts_occurred_at(now - timedelta(days=7, seconds=1), now)
    assert sync_window.accepts_occurred_at(now + timedelta(minutes=5), now)
    assert not sync_window.accepts_occurred_at(now + timedelta(minutes=5, seconds=1), now)


def test_absent_entry_requires_reason():
    with pytest.raises(InvalidAttendanceError):
        make_attendance(status=S.ABSENT, reason=" ")
    assert make_attendance(status=S.ABSENT, reason="sick").reason == "sick"
    assert make_attendance(status=S.LATE).reason is None


def test_room_coverage_alert():
    assert RoomCoverage(required=4, assigned=5, absent=2, present=3).below_minimum
    assert not RoomCoverage(required=3, assigned=5, absent=2, present=3).below_minimum
    assert not RoomCoverage(required=0, assigned=0, absent=0, present=0).below_minimum


def test_site_coverage_sums_rooms():
    site = SiteCoverage(
        2, "Puebla",
        (RoomCoverage(4, 5, 2, 3), RoomCoverage(2, 3, 0, 3), RoomCoverage(0, 1, 1, 0)),
    )
    assert (site.required, site.assigned, site.absent, site.present) == (6, 9, 3, 6)
    assert site.rooms_below_minimum == 1 and not site.complete
    assert SiteCoverage(1, "X", ()).complete
