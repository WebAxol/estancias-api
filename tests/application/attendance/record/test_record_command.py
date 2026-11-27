import pytest

from src.application.attendance.record.record_command import (
    AttendanceRecordItem,
    RecordAttendanceCommand,
)
from src.application.errors import InvalidCommandError
from src.domain.models.attendance_entry import AttendanceStatus as S
from tests.fakes import make_principal


def command(*entries, principal=None):
    return RecordAttendanceCommand(principal=principal or make_principal(), entries=tuple(entries))


def test_valid_command():
    cmd = command(AttendanceRecordItem(1, S.ON_TIME), AttendanceRecordItem(2, S.ABSENT, "sick"))
    assert len(cmd.entries) == 2


def test_requires_principal():
    with pytest.raises(InvalidCommandError, match="principal"):
        RecordAttendanceCommand(principal=None, entries=(AttendanceRecordItem(1, S.LATE),))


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
        command(AttendanceRecordItem(1, S.LATE), AttendanceRecordItem(1, S.ABSENT, "sick"))


@pytest.mark.parametrize("reason", [None, "", "   "])
def test_absent_requires_non_blank_reason(reason):
    with pytest.raises(InvalidCommandError, match="reason"):
        command(AttendanceRecordItem(1, S.ABSENT, reason))


def test_late_reason_is_optional_but_limited():
    assert command(AttendanceRecordItem(1, S.LATE))
    with pytest.raises(InvalidCommandError, match="255"):
        command(AttendanceRecordItem(1, S.LATE, "x" * 256))


def test_rejects_naive_occurred_at():
    from datetime import datetime
    with pytest.raises(InvalidCommandError, match="occurred_at"):
        command(AttendanceRecordItem(1, S.LATE, occurred_at=datetime(2025, 1, 1)))
