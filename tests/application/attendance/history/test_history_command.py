from datetime import date, datetime

import pytest

from src.application.attendance.history.history_command import AttendanceHistoryCommand
from src.application.errors import InvalidCommandError
from src.domain.errors import InvalidPageError
from src.domain.models.attendance_entry import AttendanceStatus
from tests.fakes import make_principal

FROM = date(2025, 1, 1)


def make(**fields):
    fields.setdefault("date_from", FROM)
    fields.setdefault("date_to", FROM)
    return AttendanceHistoryCommand(make_principal(), **fields)


def test_accepts_filters_and_builds_page():
    c = make(employee_id=3, status=AttendanceStatus.LATE, room_id=2, subsidiary_id=1,
             limit=10, offset=5)
    assert (c.employee_id, c.status, c.room_id, c.subsidiary_id) == (3, AttendanceStatus.LATE, 2, 1)
    assert (c.page.limit, c.page.offset) == (10, 5)


def test_requires_principal():
    with pytest.raises(InvalidCommandError, match="principal"):
        AttendanceHistoryCommand(None, FROM, FROM)


@pytest.mark.parametrize("field", ["date_from", "date_to"])
@pytest.mark.parametrize("value", [None, "2025-01-01", datetime(2025, 1, 1)])
def test_dates_are_required_dates(field, value):
    with pytest.raises(InvalidCommandError, match=field):
        make(**{field: value})


def test_range_of_92_days_is_accepted_and_93_is_not():
    assert make(date_to=date(2025, 4, 3)).date_to == date(2025, 4, 3)  # 92 days apart
    with pytest.raises(InvalidCommandError, match="92"):
        make(date_to=date(2025, 4, 4))


def test_rejects_inverted_range():
    with pytest.raises(InvalidCommandError, match="date_to"):
        make(date_from=date(2025, 1, 2), date_to=date(2025, 1, 1))


@pytest.mark.parametrize("field", ["employee_id", "room_id", "subsidiary_id"])
@pytest.mark.parametrize("value", ["x", 0, -1, True])
def test_rejects_bad_ids(field, value):
    with pytest.raises(InvalidCommandError, match=field):
        make(**{field: value})


def test_rejects_bad_status():
    with pytest.raises(InvalidCommandError, match="status"):
        make(status="LATE")


@pytest.mark.parametrize("fields", [{"limit": 0}, {"limit": 1001}, {"offset": -1}, {"limit": "x"}])
def test_rejects_bad_page(fields):
    with pytest.raises(InvalidPageError):
        make(**fields)
