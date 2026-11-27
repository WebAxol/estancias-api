from datetime import time, timedelta
from uuid import uuid4

import pytest

from src.application.attendance.me.arrive.arrive_command import ArriveSelfCommand
from src.application.attendance.me.arrive.arrive_usecase import ArriveSelfUseCase
from src.application.errors import (
    AttendanceAlreadyRecordedError,
    ClientUuidConflictError,
    InvalidCommandError,
)
from src.domain.errors import AccessDeniedError
from src.domain.models.attendance_entry import AttendanceStatus as S
from src.domain.models.employee import DayOfWeek, RecordMetadata, Schedule, ScheduleDay
from src.domain.models.role_name import RoleName
from tests.fakes import (
    NOW,
    FakeAttendanceRepository,
    FakeClock,
    FakeEmployeeRepository,
    FakeScheduleRepository,
    FakeSubsidiaryRepository,
    make_attendance,
    make_employee,
    make_principal,
)

# NOW is Wednesday 2025-01-01 12:00 UTC, which is 06:00 in America/Mexico_City.
# The shift starts at 05:50, so NOW is exactly at the end of the 10 minute grace.
META = RecordMetadata(created_by=1, lastly_updated_by=1, created_at=NOW, lastly_updated_at=NOW)
SCHEDULE = Schedule(
    id=7,
    name="Morning",
    metadata=META,
    days=(ScheduleDay(DayOfWeek.WEDNESDAY, time(5, 50), time(14, 0)),),
)


def build(employee=None, attendances=(), schedules=(SCHEDULE,)):
    employee = employee or make_employee(id=10, schedule_id=7)
    repo = FakeAttendanceRepository(*attendances)
    use_case = ArriveSelfUseCase(
        FakeEmployeeRepository(employee),
        FakeSubsidiaryRepository(),
        FakeScheduleRepository(*schedules),
        repo,
        FakeClock(),
    )
    return use_case, repo


def arrive(use_case, role=RoleName.EMPLOYEE, **fields):
    return use_case.execute(ArriveSelfCommand(make_principal(role), **fields))


def test_arrival_within_grace_is_on_time():
    use_case, repo = build()
    result = arrive(use_case, occurred_at=NOW)
    assert (result.entry.status, result.schedule_missing, result.duplicate) == (
        S.ON_TIME, False, False,
    )
    assert repo.items == [result.entry]
    assert result.entry.employee_id == 10
    assert result.entry.registered_by == 10


def test_arrival_after_grace_is_late():
    use_case, _ = build()
    result = arrive(use_case, occurred_at=NOW + timedelta(minutes=1))
    assert result.entry.status is S.LATE


def test_default_occurred_at_is_server_time():
    use_case, _ = build()
    result = arrive(use_case)
    assert result.entry.occurred_at == NOW
    assert str(result.entry.work_date) == "2025-01-01"


def test_without_schedule_is_on_time_and_marked_missing():
    use_case, _ = build(employee=make_employee(id=10, schedule_id=None))
    result = arrive(use_case)
    assert (result.entry.status, result.schedule_missing) == (S.ON_TIME, True)


def test_schedule_without_entry_for_the_weekday_is_marked_missing():
    thursday = Schedule(
        id=7, name="T", metadata=META,
        days=(ScheduleDay(DayOfWeek.THURSDAY, time(6, 0), time(14, 0)),),
    )
    use_case, _ = build(schedules=(thursday,))
    assert arrive(use_case).schedule_missing is True


def test_work_date_uses_site_time_zone_not_utc():
    use_case, _ = build()
    # 03:00 UTC on January 1st is still December 31st in Mexico City (21:00).
    result = arrive(use_case, occurred_at=NOW - timedelta(hours=9))
    assert str(result.entry.work_date) == "2024-12-31"


def test_second_arrival_for_the_day_conflicts():
    use_case, _ = build(attendances=[make_attendance(employee_id=10, work_date=NOW.date())])
    with pytest.raises(AttendanceAlreadyRecordedError):
        arrive(use_case)


def test_same_client_uuid_returns_stored_entry_as_duplicate():
    use_case, repo = build()
    key = uuid4()
    first = arrive(use_case, client_uuid=key)
    second = arrive(use_case, client_uuid=key)
    assert second.duplicate is True
    assert second.entry == first.entry
    assert len(repo.items) == 1


def test_client_uuid_of_another_record_conflicts():
    key = uuid4()
    use_case, _ = build(attendances=[make_attendance(employee_id=11, client_uuid=key)])
    with pytest.raises(ClientUuidConflictError):
        arrive(use_case, client_uuid=key)


@pytest.mark.parametrize("offset", [timedelta(minutes=6), -timedelta(days=8)])
def test_occurred_at_outside_window_is_rejected(offset):
    use_case, _ = build()
    with pytest.raises(InvalidCommandError, match="occurred_at"):
        arrive(use_case, occurred_at=NOW + offset)


def test_offline_arrival_of_an_earlier_day_keeps_that_work_date():
    use_case, _ = build()
    result = arrive(use_case, occurred_at=NOW - timedelta(days=1))
    assert str(result.entry.work_date) == "2024-12-31"


@pytest.mark.parametrize("role", [RoleName.EMPLOYEE, RoleName.COORDINATOR, RoleName.MANAGER])
def test_roles_with_write_attendance_local_can_arrive(role):
    use_case, _ = build()
    assert arrive(use_case, role=role).entry.status is S.ON_TIME


def test_director_without_the_permission_is_denied():
    use_case, repo = build()
    with pytest.raises(AccessDeniedError):
        arrive(use_case, role=RoleName.DIRECTOR)
    assert repo.items == []
