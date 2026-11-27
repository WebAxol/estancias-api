from datetime import timedelta
from uuid import uuid4

import pytest

from src.application.attendance.me.exit.exit_command import ExitSelfCommand
from src.application.attendance.me.exit.exit_usecase import ExitSelfUseCase
from src.application.errors import (
    AttendanceAlreadyRecordedError,
    ClientUuidConflictError,
    InvalidCommandError,
    NoArrivalError,
)
from src.domain.errors import AccessDeniedError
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
    repo = FakeAttendanceRepository(*attendances)
    use_case = ExitSelfUseCase(
        FakeEmployeeRepository(make_employee(id=10)), FakeSubsidiaryRepository(), repo, FakeClock()
    )
    return use_case, repo


def leave(use_case, role=RoleName.EMPLOYEE, **fields):
    return use_case.execute(ExitSelfCommand(make_principal(role), **fields))


@pytest.mark.parametrize("arrival", [S.ON_TIME, S.LATE])
def test_exit_after_arrival_is_stored(arrival):
    use_case, repo = build(make_attendance(employee_id=10, status=arrival))
    result = leave(use_case)
    assert (result.entry.status, result.duplicate) == (S.EXITED, False)
    assert result.entry.employee_id == 10
    assert len(repo.items) == 2


def test_exit_without_arrival_conflicts():
    use_case, repo = build()
    with pytest.raises(NoArrivalError):
        leave(use_case)
    assert repo.items == []


def test_exit_after_absent_conflicts():
    use_case, _ = build(make_attendance(employee_id=10, status=S.ABSENT))
    with pytest.raises(NoArrivalError):
        leave(use_case)


def test_second_exit_conflicts():
    use_case, _ = build(
        make_attendance(employee_id=10, status=S.ON_TIME),
        make_attendance(employee_id=10, status=S.EXITED),
    )
    with pytest.raises(AttendanceAlreadyRecordedError):
        leave(use_case)


def test_same_client_uuid_returns_stored_entry_as_duplicate():
    key = uuid4()
    use_case, repo = build(make_attendance(employee_id=10, status=S.ON_TIME))
    first = leave(use_case, client_uuid=key)
    second = leave(use_case, client_uuid=key)
    assert second.duplicate is True and second.entry == first.entry
    assert len(repo.items) == 2


def test_client_uuid_of_an_arrival_conflicts():
    key = uuid4()
    use_case, _ = build(make_attendance(employee_id=10, status=S.ON_TIME, client_uuid=key))
    with pytest.raises(ClientUuidConflictError):
        leave(use_case, client_uuid=key)


def test_occurred_at_in_the_future_is_rejected():
    use_case, _ = build(make_attendance(employee_id=10))
    with pytest.raises(InvalidCommandError, match="occurred_at"):
        leave(use_case, occurred_at=NOW + timedelta(minutes=6))


def test_offline_exit_uses_the_work_date_of_occurred_at():
    yesterday = NOW - timedelta(days=1)
    use_case, _ = build(make_attendance(employee_id=10, at=yesterday))
    result = leave(use_case, occurred_at=yesterday + timedelta(hours=8))
    assert str(result.entry.work_date) == "2024-12-31"


def test_director_without_the_permission_is_denied():
    use_case, _ = build(make_attendance(employee_id=10))
    with pytest.raises(AccessDeniedError):
        leave(use_case, role=RoleName.DIRECTOR)
