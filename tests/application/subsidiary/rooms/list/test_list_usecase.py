import pytest

from src.application.errors import InvalidCommandError
from src.application.subsidiary.rooms.list.list_command import ListRoomsCommand
from src.application.subsidiary.rooms.list.list_usecase import ListRoomsUseCase
from src.domain.errors import AccessDeniedError
from src.domain.models.role_name import RoleName
from tests.fakes import FakeEmployeeRepository, FakeSubsidiaryRepository, make_employee, make_principal


def run(role, subsidiary_id=None):
    employees = FakeEmployeeRepository(
        make_employee(id=1, email="a@x.com", room_id=1),
        make_employee(id=2, email="b@x.com", room_id=1),
    )
    repo = FakeSubsidiaryRepository(rooms=((1, 1), (2, 2)), employees=employees)
    return ListRoomsUseCase(repo).execute(
        ListRoomsCommand(make_principal(role), subsidiary_id)
    )


@pytest.mark.parametrize("role", [RoleName.MANAGER, RoleName.COORDINATOR])
def test_local_caller_sees_own_site_rooms_with_counts(role):
    views = run(role)
    assert [(v.room.id, v.assigned_count) for v in views] == [(1, 2)]


def test_director_filters_by_site():
    assert [v.room.id for v in run(RoleName.DIRECTOR)] == [1, 2]
    assert [v.room.id for v in run(RoleName.DIRECTOR, 2)] == [2]


def test_local_caller_denied_for_another_site():
    with pytest.raises(AccessDeniedError):
        run(RoleName.MANAGER, 2)


def test_employee_role_is_denied():
    with pytest.raises(AccessDeniedError):
        run(RoleName.EMPLOYEE)


@pytest.mark.parametrize("value", [0, -1, True, "1"])
def test_command_rejects_invalid_site(value):
    with pytest.raises(InvalidCommandError, match="subsidiary_id"):
        ListRoomsCommand(make_principal(RoleName.MANAGER), value)
