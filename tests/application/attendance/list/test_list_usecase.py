from datetime import date

import pytest

from src.application.attendance.list.list_command import ListAttendanceCommand
from src.application.attendance.list.list_usecase import ListAttendanceUseCase
from src.application.errors import RoomNotFoundError, SubsidiaryNotFoundError
from src.domain.errors import AccessDeniedError
from src.domain.models.access import Scope
from src.domain.models.attendance_view import RoomSheet
from src.domain.models.coverage import RoomCoverage
from src.domain.models.role_name import RoleName
from src.domain.models.subsidiary import Room
from tests.fakes import FakeAttendanceQuery, FakeSubsidiaryRepository, make_principal

DAY = date(2025, 1, 1)
SHEET = RoomSheet(
    room=Room(1, 1, "R1", 2),
    work_date=DAY,
    employees=(),
    coverage=RoomCoverage(required=2, assigned=2, absent=0, present=2),
)


def build():
    query = FakeAttendanceQuery(sheets=[SHEET])
    return ListAttendanceUseCase(query, FakeSubsidiaryRepository()), query


def run(use_case, principal, **fields):
    return use_case.execute(ListAttendanceCommand(principal, **fields))


def test_coordinator_is_scoped_to_own_room():
    use_case, query = build()
    p = make_principal(RoleName.COORDINATOR, subsidiary_id=1, room_id=1)
    assert run(use_case, p, date=DAY) == [SHEET]
    assert query.calls == [("day_sheet", Scope(subsidiary_id=1, room_id=1), DAY)]


def test_manager_is_scoped_to_own_site_with_optional_room():
    use_case, query = build()
    p = make_principal(RoleName.MANAGER, subsidiary_id=1)
    run(use_case, p)
    run(use_case, p, room_id=1)
    assert query.calls[0] == ("day_sheet", Scope(subsidiary_id=1), None)
    assert query.calls[1][1] == Scope(subsidiary_id=1, room_id=1)


def test_director_sees_all_sites_or_a_requested_one():
    use_case, query = build()
    p = make_principal(RoleName.DIRECTOR)
    run(use_case, p)
    run(use_case, p, subsidiary_id=2, room_id=2)
    assert query.calls[0][1] == Scope(subsidiary_id=None)
    assert query.calls[1][1] == Scope(subsidiary_id=2, room_id=2)


def test_employee_gets_403():
    use_case, query = build()
    with pytest.raises(AccessDeniedError):
        run(use_case, make_principal(RoleName.EMPLOYEE))
    assert query.calls == []


def test_coordinator_without_room_gets_403():
    use_case, _ = build()
    with pytest.raises(AccessDeniedError):
        run(use_case, make_principal(RoleName.COORDINATOR, room_id=None))


def test_coordinator_cannot_ask_for_another_room_or_site():
    use_case, _ = build()
    p = make_principal(RoleName.COORDINATOR, subsidiary_id=1, room_id=1)
    with pytest.raises(AccessDeniedError):
        run(use_case, p, room_id=2)
    with pytest.raises(AccessDeniedError):
        run(use_case, p, subsidiary_id=2)


def test_manager_cannot_ask_for_another_site():
    use_case, query = build()
    with pytest.raises(AccessDeniedError):
        run(use_case, make_principal(RoleName.MANAGER, subsidiary_id=1), subsidiary_id=2)
    assert query.calls == []


def test_manager_asking_for_room_of_another_site_gets_404():
    use_case, _ = build()
    with pytest.raises(RoomNotFoundError):
        run(use_case, make_principal(RoleName.MANAGER, subsidiary_id=1), room_id=2)


def test_unknown_site_or_room_gets_404_for_director():
    use_case, _ = build()
    p = make_principal(RoleName.DIRECTOR)
    with pytest.raises(SubsidiaryNotFoundError):
        run(use_case, p, subsidiary_id=99)
    with pytest.raises(RoomNotFoundError):
        run(use_case, p, room_id=99)
