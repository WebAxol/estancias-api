from datetime import date

import pytest

from src.application.attendance.list.list_command import ListAttendanceCommand
from src.application.errors import InvalidCommandError
from tests.fakes import make_principal


def test_accepts_principal_and_filters():
    p = make_principal()
    c = ListAttendanceCommand(p, date=date(2025, 1, 1), subsidiary_id=1, room_id=2)
    assert (c.principal, c.subsidiary_id, c.room_id) == (p, 1, 2)


def test_requires_principal():
    with pytest.raises(InvalidCommandError, match="principal"):
        ListAttendanceCommand(principal=None)


@pytest.mark.parametrize("field", ["subsidiary_id", "room_id"])
@pytest.mark.parametrize("value", ["x", 0, -1, True])
def test_rejects_bad_ids(field, value):
    with pytest.raises(InvalidCommandError, match=field):
        ListAttendanceCommand(make_principal(), **{field: value})


def test_rejects_bad_date():
    with pytest.raises(InvalidCommandError, match="date"):
        ListAttendanceCommand(make_principal(), date="2025-01-01")
