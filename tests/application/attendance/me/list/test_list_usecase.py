from datetime import date, timedelta

import pytest

from src.application.attendance.me.list.list_command import ListMyAttendanceCommand
from src.application.attendance.me.list.list_usecase import ListMyAttendanceUseCase
from src.application.errors import InvalidCommandError
from src.domain.models.attendance_entry import AttendanceStatus as S
from src.domain.models.role_name import RoleName
from tests.fakes import (
    NOW,
    FakeAttendanceRepository,
    FakeClock,
    FakeEmployeeRepository,
    FakeSubsidiaryRepository,
    make_attendance,
    make_employee,
    make_principal,
)


def build(*attendances):
    return ListMyAttendanceUseCase(
        FakeEmployeeRepository(make_employee(id=10)),
        FakeSubsidiaryRepository(),
        FakeAttendanceRepository(*attendances),
        FakeClock(),
    )


def test_returns_only_own_entries_of_today():
    mine = make_attendance(employee_id=10)
    exit_ = make_attendance(employee_id=10, status=S.EXITED)
    use_case = build(
        mine, exit_,
        make_attendance(employee_id=11),
        make_attendance(employee_id=10, at=NOW - timedelta(days=1)),
    )
    assert use_case.execute(ListMyAttendanceCommand(make_principal())) == [mine, exit_]


def test_date_filter_selects_that_day():
    old = make_attendance(employee_id=10, at=NOW - timedelta(days=1))
    use_case = build(old, make_attendance(employee_id=10))
    result = use_case.execute(ListMyAttendanceCommand(make_principal(), date(2024, 12, 31)))
    assert result == [old]


def test_empty_when_nothing_registered():
    assert build().execute(ListMyAttendanceCommand(make_principal())) == []


@pytest.mark.parametrize("role", list(RoleName))
def test_every_role_can_read_own_entries(role):
    assert build().execute(ListMyAttendanceCommand(make_principal(role))) == []


def test_command_rejects_bad_date():
    with pytest.raises(InvalidCommandError, match="date"):
        ListMyAttendanceCommand(make_principal(), date="2025-01-01")
