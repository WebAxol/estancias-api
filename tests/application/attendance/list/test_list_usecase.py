from datetime import timedelta

import pytest

from src.application.attendance.list.list_command import ListAttendanceCommand
from src.application.attendance.list.list_usecase import ListAttendanceUseCase
from src.application.errors import (
    AuthenticationError,
    EmployeeNotFoundError,
    ForbiddenError,
)
from src.domain.models.employee_attendance import AttendanceStatus as S
from tests.fakes import (
    NOW,
    FakeAttendanceRepository,
    FakeClock,
    FakeEmployeeRepository,
    FakeRevokedTokenCache,
    make_attendance,
    make_employee,
    make_session,
)


@pytest.fixture
def revoked():
    return FakeRevokedTokenCache()


@pytest.fixture
def attendances():
    return FakeAttendanceRepository()


@pytest.fixture
def usecase(revoked, attendances):
    employees = FakeEmployeeRepository(
        make_employee(id=10, email="a@x.com", subsidiary_id=7, room_id=1),
        make_employee(id=11, email="b@x.com", subsidiary_id=7, room_id=1),
        make_employee(id=12, email="c@x.com", subsidiary_id=7, room_id=1),
        make_employee(id=13, email="d@x.com", subsidiary_id=7, room_id=2),
        make_employee(id=14, email="e@x.com", subsidiary_id=7),
    )
    return ListAttendanceUseCase(employees, attendances, revoked, FakeClock())


def run(usecase, session=None):
    return usecase.execute(ListAttendanceCommand(session=session or make_session()))


def test_lists_every_employee_of_the_room_even_without_records(usecase):
    result = run(usecase)
    assert sorted(s.employee.id for s in result) == [10, 11, 12]
    assert all(s.attendances == () for s in result)


def test_attaches_todays_entries_to_their_employee(usecase, attendances):
    attendances.items.append(make_attendance(11, S.LATE))
    attendances.items.append(make_attendance(12, S.ABSENT))
    by_id = {s.employee.id: s for s in run(usecase)}
    assert [a.status for a in by_id[11].attendances] == [S.LATE]
    assert [a.status for a in by_id[12].attendances] == [S.ABSENT]
    assert by_id[10].attendances == ()


def test_includes_every_entry_of_the_day(usecase, attendances):
    attendances.items.append(make_attendance(11, S.EXITED))
    attendances.items.append(make_attendance(11, S.ON_TIME))
    by_id = {s.employee.id: s for s in run(usecase)}
    assert sorted(a.status.value for a in by_id[11].attendances) == ["EXITED", "ON_TIME"]


def test_ignores_entries_of_other_days(usecase, attendances):
    attendances.items.append(make_attendance(11, S.ON_TIME, at=NOW - timedelta(days=1)))
    by_id = {s.employee.id: s for s in run(usecase)}
    assert by_id[11].attendances == ()


def test_excludes_employees_of_other_rooms(usecase, attendances):
    attendances.items.append(make_attendance(13, S.ON_TIME))
    ids = [s.employee.id for s in run(usecase)]
    assert 13 not in ids and 14 not in ids


def test_caller_without_room_is_forbidden(usecase):
    with pytest.raises(ForbiddenError):
        run(usecase, make_session(employee_id=14))


def test_unknown_caller(usecase):
    with pytest.raises(EmployeeNotFoundError):
        run(usecase, make_session(employee_id=999))


def test_expired_session(usecase):
    session = make_session(
        issued_at=NOW - timedelta(hours=2), expires_at=NOW - timedelta(hours=1)
    )
    with pytest.raises(AuthenticationError):
        run(usecase, session)


def test_revoked_session(usecase, revoked):
    revoked.revoke("token-1", 1, NOW + timedelta(hours=1))
    with pytest.raises(AuthenticationError):
        run(usecase)
