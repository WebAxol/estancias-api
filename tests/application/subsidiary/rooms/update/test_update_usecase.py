import pytest

from src.application.errors import InvalidCommandError, RoomNameTakenError, RoomNotFoundError
from src.application.subsidiary.rooms.update.update_command import UpdateRoomCommand
from src.application.subsidiary.rooms.update.update_usecase import UpdateRoomUseCase
from src.domain.errors import AccessDeniedError
from src.domain.models.role_name import RoleName
from tests.fakes import FakeSubsidiaryRepository, make_principal


@pytest.fixture
def repo():
    return FakeSubsidiaryRepository(rooms=((1, 1), (2, 2), (3, 1)))


def update(repo, role, room_id=1, name=None, required=None):
    return UpdateRoomUseCase(repo).execute(
        UpdateRoomCommand(make_principal(role), room_id, name, required)
    )


def test_manager_updates_room_of_own_site(repo):
    room = update(repo, RoleName.MANAGER, name="Renamed", required=5)
    assert (room.name, room.required_personal, room.subsidiary_id) == ("Renamed", 5, 1)
    assert repo.find_room(1) == room


def test_partial_update_keeps_other_field(repo):
    assert update(repo, RoleName.MANAGER, required=7).name == "R1"


def test_director_updates_any_site(repo):
    assert update(repo, RoleName.DIRECTOR, room_id=2, required=1).required_personal == 1


def test_manager_denied_for_room_of_another_site(repo):
    with pytest.raises(AccessDeniedError):
        update(repo, RoleName.MANAGER, room_id=2, required=1)


@pytest.mark.parametrize("role", [RoleName.COORDINATOR, RoleName.EMPLOYEE])
def test_roles_without_write_are_denied_even_for_missing_room(repo, role):
    with pytest.raises(AccessDeniedError):
        update(repo, role, room_id=999, required=1)


def test_missing_room_is_not_found(repo):
    with pytest.raises(RoomNotFoundError):
        update(repo, RoleName.MANAGER, room_id=999, required=1)


def test_duplicate_name_conflicts(repo):
    with pytest.raises(RoomNameTakenError):
        update(repo, RoleName.MANAGER, room_id=1, name="R3")


@pytest.mark.parametrize(
    "room_id,name,required,field",
    [(0, "A", None, "room_id"), (1, None, None, "at least one"), (1, " ", None, "name"),
     (1, None, -1, "required_personal"), (1, None, True, "required_personal")],
)
def test_command_validation(room_id, name, required, field):
    with pytest.raises(InvalidCommandError, match=field):
        UpdateRoomCommand(make_principal(RoleName.MANAGER), room_id, name, required)
