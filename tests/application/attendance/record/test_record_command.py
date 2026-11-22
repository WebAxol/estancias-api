import pytest

from src.application.attendance.record.record_command import (
    AttendanceEntry,
    RecordAttendanceCommand,
)
from src.application.errors import InvalidCommandError
from src.domain.models.employee_attendance import AttendanceStatus as S
from tests.fakes import make_session


def command(*entries, session=None):
    return RecordAttendanceCommand(session=session or make_session(), entries=tuple(entries))


def test_valid_command():
    cmd = command(AttendanceEntry(1, S.ON_TIME), AttendanceEntry(2, S.ABSENT))
    assert len(cmd.entries) == 2


def test_requires_session():
    with pytest.raises(InvalidCommandError, match="session"):
        RecordAttendanceCommand(session=None, entries=(AttendanceEntry(1, S.LATE),))


def test_rejects_empty_entries():
    with pytest.raises(InvalidCommandError, match="entries"):
        command()


def test_rejects_exited():
    with pytest.raises(InvalidCommandError, match="status"):
        command(AttendanceEntry(1, S.EXITED))


@pytest.mark.parametrize("value", [0, -1, True, "1", None])
def test_rejects_invalid_employee_id(value):
    with pytest.raises(InvalidCommandError, match="employee_id"):
        command(AttendanceEntry(value, S.LATE))


def test_rejects_non_enum_status():
    with pytest.raises(InvalidCommandError, match="status"):
        command(AttendanceEntry(1, "LATE"))


def test_rejects_repeated_employee():
    with pytest.raises(InvalidCommandError, match="repeated"):
        command(AttendanceEntry(1, S.LATE), AttendanceEntry(1, S.ABSENT))
