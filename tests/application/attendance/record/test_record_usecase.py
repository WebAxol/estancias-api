from datetime import timedelta
from uuid import uuid4

import pytest

from src.application.attendance.record.record_command import (
    AttendanceRecordItem,
    RecordAttendanceCommand,
)
from src.application.attendance.record.record_usecase import RecordAttendanceUseCase
from src.application.errors import (
    AttendanceAlreadyRecordedError,
    ClientUuidConflictError,
    EmployeeNotFoundError,
    InvalidCommandError,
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


class CountingEmployees(FakeEmployeeRepository):
    def __init__(self, *employees):
        super().__init__(*employees)
        self.list_by_ids_calls = 0
        self.find_by_id_calls = 0

    def list_by_ids(self, employee_ids):
        self.list_by_ids_calls += 1
        return super().list_by_ids(employee_ids)

    def find_by_id(self, employee_id):
        self.find_by_id_calls += 1
        return super().find_by_id(employee_id)


@pytest.fixture
def attendances():
    return FakeAttendanceRepository()


@pytest.fixture
def employees():
    return CountingEmployees(
        make_employee(id=10, email="a@x.com", subsidiary_id=1, room_id=1),
        make_employee(id=11, email="b@x.com", subsidiary_id=1, room_id=1),
        make_employee(id=12, email="c@x.com", subsidiary_id=1, room_id=1),
        make_employee(id=13, email="e@x.com", subsidiary_id=1, room_id=2),
        make_employee(id=20, email="d@x.com", subsidiary_id=2, room_id=2),
        make_employee(id=14, email="f@x.com", subsidiary_id=1),
    )


@pytest.fixture
def usecase(employees, attendances):
    return RecordAttendanceUseCase(
        employees, FakeSubsidiaryRepository(), attendances, FakeClock()
    )


def coordinator(room_id=1):
    return make_principal(RoleName.COORDINATOR, subsidiary_id=1, room_id=room_id)


def manager():
    return make_principal(RoleName.MANAGER, subsidiary_id=1)


def item(employee_id, status, **fields):
    reason = "sick" if status is S.ABSENT else None
    return AttendanceRecordItem(employee_id, status, fields.pop("reason", reason), **fields)


def record(usecase, *items, principal=None):
    return usecase.execute(
        RecordAttendanceCommand(principal=principal or coordinator(), entries=tuple(items))
    )


def test_coordinator_records_own_room_in_request_order_with_audit(usecase, attendances):
    result = record(
        usecase, item(11, S.ON_TIME), item(12, S.ABSENT), item(10, S.LATE)
    )
    assert [(a.employee_id, a.status) for a in result.entries] == [
        (11, S.ON_TIME),
        (12, S.ABSENT),
        (10, S.LATE),
    ]
    assert all(a.id is not None for a in result.entries)
    assert all(a.registered_by == 10 and a.registered_at == NOW for a in result.entries)
    assert result.created and not result.duplicates
    assert len(attendances.items) == 3


def test_manager_records_any_room_of_own_site(usecase):
    result = record(usecase, item(11, S.ON_TIME), item(13, S.LATE), principal=manager())
    assert len(result.entries) == 2


def test_uses_one_list_by_ids_query_and_no_per_employee_lookup(usecase, employees):
    record(usecase, item(10, S.ON_TIME), item(11, S.ON_TIME), item(12, S.ON_TIME))
    assert employees.list_by_ids_calls == 1
    assert employees.find_by_id_calls == 0


@pytest.mark.parametrize("role", [RoleName.EMPLOYEE, RoleName.DIRECTOR])
def test_denied_roles_get_403(usecase, attendances, role):
    with pytest.raises(AccessDeniedError):
        record(usecase, item(11, S.ON_TIME), principal=make_principal(role, room_id=1))
    assert attendances.save_calls == 0


def test_coordinator_cannot_record_another_room(usecase, attendances):
    with pytest.raises(AccessDeniedError):
        record(usecase, item(11, S.ON_TIME), item(13, S.ON_TIME))
    assert attendances.save_calls == 0


def test_employee_without_room_is_denied_for_coordinator(usecase):
    with pytest.raises(AccessDeniedError):
        record(usecase, item(14, S.ON_TIME))


@pytest.mark.parametrize("principal", [coordinator(), manager()])
def test_other_site_is_denied(usecase, attendances, principal):
    with pytest.raises(AccessDeniedError):
        record(usecase, item(11, S.ON_TIME), item(20, S.ON_TIME), principal=principal)
    assert attendances.save_calls == 0


def test_unknown_employee_is_404_and_saves_nothing(usecase, attendances):
    with pytest.raises(EmployeeNotFoundError):
        record(usecase, item(11, S.ON_TIME), item(999, S.ON_TIME))
    assert attendances.save_calls == 0


def test_allows_arrival_after_exited_only(usecase, attendances):
    attendances.items.append(make_attendance(11, S.EXITED))
    assert record(usecase, item(11, S.ON_TIME)).entries[0].status is S.ON_TIME


def test_previous_day_does_not_conflict(usecase, attendances):
    attendances.items.append(make_attendance(11, S.ON_TIME, at=NOW - timedelta(days=1)))
    assert record(usecase, item(11, S.ON_TIME))


@pytest.mark.parametrize("existing", [S.ON_TIME, S.LATE, S.ABSENT])
def test_second_arrival_same_day_is_409_for_whole_request(usecase, attendances, existing):
    attendances.items.append(make_attendance(11, existing))
    with pytest.raises(AttendanceAlreadyRecordedError):
        record(usecase, item(12, S.ON_TIME), item(11, S.LATE))
    assert attendances.save_calls == 0
    assert len(attendances.items) == 1


def test_occurred_at_outside_window_is_rejected(usecase, attendances):
    with pytest.raises(InvalidCommandError):
        record(usecase, item(11, S.ON_TIME, occurred_at=NOW - timedelta(days=8)))
    assert attendances.save_calls == 0


def test_replay_of_all_client_uuids_returns_duplicates_without_saving(usecase, attendances):
    a, b = uuid4(), uuid4()
    first = record(usecase, item(11, S.ON_TIME, client_uuid=a), item(12, S.LATE, client_uuid=b))
    replay = record(usecase, item(11, S.ON_TIME, client_uuid=a), item(12, S.LATE, client_uuid=b))
    assert first.created and not replay.created
    assert replay.duplicates == {11, 12}
    assert [e.id for e in replay.entries] == [e.id for e in first.entries]
    assert attendances.save_calls == 1


def test_partial_replay_saves_only_the_new_items(usecase, attendances):
    a = uuid4()
    record(usecase, item(11, S.ON_TIME, client_uuid=a))
    result = record(usecase, item(11, S.ON_TIME, client_uuid=a), item(12, S.ON_TIME, client_uuid=uuid4()))
    assert result.created and result.duplicates == {11}
    assert len(attendances.items) == 2


def test_client_uuid_of_another_employee_conflicts(usecase):
    a = uuid4()
    record(usecase, item(11, S.ON_TIME, client_uuid=a))
    with pytest.raises(ClientUuidConflictError):
        record(usecase, item(12, S.ON_TIME, client_uuid=a))
