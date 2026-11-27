from datetime import timedelta
from uuid import uuid4

import pytest

from src.application.attendance.exit.exit_command import ExitAttendanceCommand, ExitItem
from src.application.attendance.exit.exit_usecase import ExitAttendanceUseCase
from src.application.errors import (
    AttendanceAlreadyRecordedError,
    ClientUuidConflictError,
    EmployeeNotFoundError,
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
    employees = FakeEmployeeRepository(
        make_employee(id=11, email="b@x.com", subsidiary_id=1, room_id=1),
        make_employee(id=12, email="c@x.com", subsidiary_id=1, room_id=1),
        make_employee(id=13, email="e@x.com", subsidiary_id=1, room_id=2),
        make_employee(id=20, email="d@x.com", subsidiary_id=2, room_id=2),
    )
    return ExitAttendanceUseCase(employees, FakeSubsidiaryRepository(), repo, FakeClock()), repo


def coordinator():
    return make_principal(RoleName.COORDINATOR, subsidiary_id=1, room_id=1)


def leave(use_case, *ids, principal=None, uuids=None, **fields):
    items = tuple(
        ExitItem(i, (uuids or {}).get(i)) for i in ids
    )
    return use_case.execute(
        ExitAttendanceCommand(principal or coordinator(), items, **fields)
    )


def arrived(*ids, status=S.ON_TIME):
    return [make_attendance(i, status) for i in ids]


def test_coordinator_exits_own_room():
    use_case, repo = build(*arrived(11, 12))
    result = leave(use_case, 11, 12)
    assert [(a.employee_id, a.status) for a in result.entries] == [(11, S.EXITED), (12, S.EXITED)]
    assert result.created and not result.duplicates
    assert all(a.registered_by == 10 for a in result.entries)


def test_manager_exits_other_room_of_own_site():
    use_case, _ = build(*arrived(13))
    result = leave(use_case, 13, principal=make_principal(RoleName.MANAGER, subsidiary_id=1))
    assert result.entries[0].status is S.EXITED


@pytest.mark.parametrize("role", [RoleName.EMPLOYEE, RoleName.DIRECTOR])
def test_denied_roles_get_403(role):
    use_case, repo = build(*arrived(11))
    with pytest.raises(AccessDeniedError):
        leave(use_case, 11, principal=make_principal(role, room_id=1))
    assert repo.save_calls == 0


def test_coordinator_cannot_exit_other_room_and_nothing_is_saved():
    use_case, repo = build(*arrived(11, 13))
    with pytest.raises(AccessDeniedError):
        leave(use_case, 11, 13)
    assert repo.save_calls == 0


def test_other_site_is_denied():
    use_case, _ = build(*arrived(20))
    with pytest.raises(AccessDeniedError):
        leave(use_case, 20, principal=make_principal(RoleName.MANAGER, subsidiary_id=1))


def test_unknown_employee_is_404():
    use_case, _ = build()
    with pytest.raises(EmployeeNotFoundError):
        leave(use_case, 999)


def test_one_employee_without_arrival_fails_all():
    use_case, repo = build(*arrived(11))
    with pytest.raises(NoArrivalError):
        leave(use_case, 11, 12)
    assert repo.save_calls == 0


def test_absent_cannot_exit():
    use_case, _ = build(*arrived(11, status=S.ABSENT))
    with pytest.raises(NoArrivalError):
        leave(use_case, 11)


def test_second_exit_conflicts():
    use_case, _ = build(*arrived(11), make_attendance(11, S.EXITED))
    with pytest.raises(AttendanceAlreadyRecordedError):
        leave(use_case, 11)


def test_occurred_at_outside_window_is_rejected():
    use_case, _ = build(*arrived(11))
    with pytest.raises(InvalidCommandError):
        leave(use_case, 11, occurred_at=NOW + timedelta(hours=1))


def test_replay_returns_duplicates_and_does_not_save_again():
    use_case, repo = build(*arrived(11, 12))
    uuids = {11: uuid4(), 12: uuid4()}
    first = leave(use_case, 11, 12, uuids=uuids)
    replay = leave(use_case, 11, 12, uuids=uuids)
    assert first.created and not replay.created
    assert replay.duplicates == {11, 12}
    assert repo.save_calls == 1


def test_client_uuid_of_an_arrival_conflicts():
    a = uuid4()
    use_case, _ = build(make_attendance(11, S.ON_TIME, client_uuid=a))
    with pytest.raises(ClientUuidConflictError):
        leave(use_case, 11, uuids={11: a})


def test_command_rejects_empty_and_repeated():
    with pytest.raises(InvalidCommandError):
        ExitAttendanceCommand(coordinator(), ())
    with pytest.raises(InvalidCommandError, match="repeated"):
        ExitAttendanceCommand(coordinator(), (ExitItem(1), ExitItem(1)))
    with pytest.raises(InvalidCommandError, match="employee_id"):
        ExitAttendanceCommand(coordinator(), (ExitItem(True),))
