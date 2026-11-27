from datetime import date

import pytest

from src.application.attendance.history.history_command import AttendanceHistoryCommand
from src.application.attendance.history.history_usecase import AttendanceHistoryUseCase
from src.application.errors import RoomNotFoundError, SubsidiaryNotFoundError
from src.domain.errors import AccessDeniedError
from src.domain.models.access import Scope
from src.domain.models.attendance_entry import AttendanceStatus
from src.domain.models.attendance_view import AttendanceView
from src.domain.models.role_name import RoleName
from tests.fakes import FakeAttendanceQuery, FakeSubsidiaryRepository, make_attendance, make_principal

FROM, TO = date(2025, 1, 1), date(2025, 1, 31)
ROWS = [
    AttendanceView(make_attendance(employee_id=i), employee_name=f"E{i}", registered_by_name="Ana")
    for i in range(1, 6)
]


def build():
    query = FakeAttendanceQuery(history=ROWS)
    return AttendanceHistoryUseCase(query, FakeSubsidiaryRepository()), query


def run(use_case, principal, **fields):
    return use_case.execute(AttendanceHistoryCommand(principal, FROM, TO, **fields))


def test_coordinator_is_scoped_to_own_room():
    use_case, query = build()
    p = make_principal(RoleName.COORDINATOR, subsidiary_id=1, room_id=1)
    run(use_case, p)
    _, filter_, _ = query.calls[0]
    assert filter_.scope == Scope(subsidiary_id=1, room_id=1)
    assert (filter_.date_from, filter_.date_to) == (FROM, TO)


def test_manager_is_scoped_to_own_site_with_filters():
    use_case, query = build()
    p = make_principal(RoleName.MANAGER, subsidiary_id=1)
    run(use_case, p, employee_id=3, status=AttendanceStatus.ABSENT, room_id=1)
    _, filter_, _ = query.calls[0]
    assert filter_.scope == Scope(subsidiary_id=1, room_id=1)
    assert (filter_.employee_id, filter_.status, filter_.room_id) == (3, AttendanceStatus.ABSENT, 1)


def test_director_sees_all_sites_or_a_requested_one():
    use_case, query = build()
    p = make_principal(RoleName.DIRECTOR)
    run(use_case, p)
    run(use_case, p, subsidiary_id=2)
    assert query.calls[0][1].scope == Scope(subsidiary_id=None)
    assert query.calls[1][1].scope == Scope(subsidiary_id=2)


def test_returns_page_with_total_and_audit_names():
    use_case, _ = build()
    result = run(use_case, make_principal(RoleName.DIRECTOR), limit=2, offset=1)
    assert result.total == 5
    assert [v.employee_name for v in result.items] == ["E2", "E3"]
    assert result.items[0].registered_by_name == "Ana"
    assert result.items[0].entry.registered_by == 10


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


def test_unknown_or_foreign_site_and_room_get_404():
    use_case, _ = build()
    director = make_principal(RoleName.DIRECTOR)
    with pytest.raises(SubsidiaryNotFoundError):
        run(use_case, director, subsidiary_id=99)
    with pytest.raises(RoomNotFoundError):
        run(use_case, director, room_id=99)
    with pytest.raises(RoomNotFoundError):
        run(use_case, make_principal(RoleName.MANAGER, subsidiary_id=1), room_id=2)
