import pytest

from src.application.attendance.record.record_command import (
    AttendanceRecordItem,
    RecordAttendanceCommand,
)
from src.application.errors import InvalidCommandError
from src.domain.models.attendance_entry import AttendanceStatus as S
from tests.fakes import make_session


def command(*entries, session=None):
    return RecordAttendanceCommand(session=session or make_session(), entries=tuple(entries))


def test_valid_command():
    cmd = command(AttendanceRecordItem(1, S.ON_TIME), AttendanceRecordItem(2, S.ABSENT))
    assert len(cmd.entries) == 2


def test_requires_session():
    with pytest.raises(InvalidCommandError, match="session"):
        RecordAttendanceCommand(session=None, entries=(AttendanceRecordItem(1, S.LATE),))


def test_rejects_empty_entries():
    with pytest.raises(InvalidCommandError, match="entries"):
        command()


def test_rejects_exited():
    with pytest.raises(InvalidCommandError, match="status"):
        command(AttendanceRecordItem(1, S.EXITED))


@pytest.mark.parametrize("value", [0, -1, True, "1", None])
def test_rejects_invalid_employee_id(value):
    with pytest.raises(InvalidCommandError, match="employee_id"):
        command(AttendanceRecordItem(value, S.LATE))


def test_rejects_non_enum_status():
    with pytest.raises(InvalidCommandError, match="status"):
        command(AttendanceRecordItem(1, "LATE"))


def test_rejects_repeated_employee():
    with pytest.raises(InvalidCommandError, match="repeated"):
        command(AttendanceRecordItem(1, S.LATE), AttendanceRecordItem(1, S.ABSENT))
