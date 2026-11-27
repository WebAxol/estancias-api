from datetime import timedelta

import pytest

from src.application.attendance.record.record_command import (
    AttendanceRecordItem,
    RecordAttendanceCommand,
)
from src.application.attendance.record.record_usecase import RecordAttendanceUseCase
from src.application.errors import (
    AttendanceAlreadyRecordedError,
    AuthenticationError,
    EmployeeNotFoundError,
    ForbiddenError,
)
from src.domain.models.attendance_entry import AttendanceStatus as S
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
        make_employee(id=20, email="d@x.com", subsidiary_id=8, room_id=1),
        make_employee(id=13, email="e@x.com", subsidiary_id=7, room_id=2),
        make_employee(id=14, email="f@x.com", subsidiary_id=7),
    )
    return RecordAttendanceUseCase(employees, attendances, revoked, FakeClock())


def command(*pairs, session=None):
    return RecordAttendanceCommand(
        session=session or make_session(),
        entries=tuple(
            AttendanceRecordItem(i, s, "sick" if s is S.ABSENT else None) for i, s in pairs
        ),
    )


def test_records_every_entry_with_audit_trail(usecase, attendances):
    result = usecase.execute(command((11, S.ON_TIME), (12, S.ABSENT), (10, S.LATE)))
    assert [(a.employee_id, a.status) for a in result] == [
        (11, S.ON_TIME),
        (12, S.ABSENT),
        (10, S.LATE),
    ]
    assert all(a.id is not None for a in result)
    assert all(a.registered_by == 10 and a.registered_at == NOW for a in result)
    assert len(attendances.items) == 3


def test_allows_new_record_after_exited_only(usecase, attendances):
    attendances.items.append(make_attendance(11, S.EXITED))
    result = usecase.execute(command((11, S.ON_TIME)))
    assert result[0].status is S.ON_TIME


def test_previous_day_does_not_conflict(usecase, attendances):
    attendances.items.append(make_attendance(11, S.ON_TIME, at=NOW - timedelta(days=1)))
    assert usecase.execute(command((11, S.ON_TIME)))


@pytest.mark.parametrize("existing", [S.ON_TIME, S.LATE, S.ABSENT])
def test_rejects_second_record_same_day_and_saves_nothing(usecase, attendances, existing):
    attendances.items.append(make_attendance(11, existing))
    with pytest.raises(AttendanceAlreadyRecordedError):
        usecase.execute(command((12, S.ON_TIME), (11, S.LATE)))
    assert attendances.save_calls == 0
    assert len(attendances.items) == 1


def test_rejects_unknown_employee_and_saves_nothing(usecase, attendances):
    with pytest.raises(EmployeeNotFoundError):
        usecase.execute(command((11, S.ON_TIME), (999, S.ON_TIME)))
    assert attendances.save_calls == 0


def test_rejects_employee_of_another_subsidiary_and_saves_nothing(usecase, attendances):
    with pytest.raises(ForbiddenError):
        usecase.execute(command((11, S.ON_TIME), (20, S.ON_TIME)))
    assert attendances.save_calls == 0


def test_rejects_employee_of_another_room_and_saves_nothing(usecase, attendances):
    with pytest.raises(ForbiddenError):
        usecase.execute(command((11, S.ON_TIME), (13, S.ON_TIME)))
    assert attendances.save_calls == 0


def test_rejects_employee_without_room(usecase, attendances):
    with pytest.raises(ForbiddenError):
        usecase.execute(command((14, S.ON_TIME)))
    assert attendances.save_calls == 0


def test_rejects_caller_without_room(usecase, attendances):
    with pytest.raises(ForbiddenError):
        usecase.execute(command((11, S.ON_TIME), session=make_session(employee_id=14)))
    assert attendances.save_calls == 0


def test_unknown_caller(usecase):
    with pytest.raises(EmployeeNotFoundError):
        usecase.execute(command((11, S.ON_TIME), session=make_session(employee_id=999)))


def test_expired_session(usecase):
    session = make_session(
        issued_at=NOW - timedelta(hours=2), expires_at=NOW - timedelta(hours=1)
    )
    with pytest.raises(AuthenticationError):
        usecase.execute(command((11, S.ON_TIME), session=session))


def test_revoked_session(usecase, revoked):
    revoked.revoke("token-1", 1, NOW + timedelta(hours=1))
    with pytest.raises(AuthenticationError):
        usecase.execute(command((11, S.ON_TIME)))
