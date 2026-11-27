import pytest

from src.application.errors import InvalidCommandError, RoomNameTakenError, SubsidiaryNotFoundError
from src.application.subsidiary.rooms.create.create_command import CreateRoomCommand
from src.application.subsidiary.rooms.create.create_usecase import CreateRoomUseCase
from src.domain.errors import AccessDeniedError
from src.domain.models.role_name import RoleName
from tests.fakes import FakeSubsidiaryRepository, make_principal


@pytest.fixture
def repo():
    return FakeSubsidiaryRepository()


def create(repo, role, name="Nueva", required=3, site=None):
    return CreateRoomUseCase(repo).execute(
        CreateRoomCommand(make_principal(role), name, required, site)
    )


def test_manager_creates_room_in_own_site(repo):
    room = create(repo, RoleName.MANAGER, " Nueva ")
    assert (room.subsidiary_id, room.name, room.required_personal) == (1, "Nueva", 3)
    assert room.id > 0
    assert repo.find_room(room.id) == room


def test_director_creates_room_in_given_site(repo):
    assert create(repo, RoleName.DIRECTOR, site=2).subsidiary_id == 2


def test_director_without_site_is_invalid(repo):
    with pytest.raises(InvalidCommandError, match="subsidiary_id"):
        create(repo, RoleName.DIRECTOR)


def test_director_unknown_site_is_not_found(repo):
    with pytest.raises(SubsidiaryNotFoundError):
        create(repo, RoleName.DIRECTOR, site=99)


def test_manager_denied_for_another_site(repo):
    with pytest.raises(AccessDeniedError):
        create(repo, RoleName.MANAGER, site=2)


@pytest.mark.parametrize("role", [RoleName.COORDINATOR, RoleName.EMPLOYEE])
def test_roles_without_write_are_denied(repo, role):
    with pytest.raises(AccessDeniedError):
        create(repo, role)


def test_duplicate_name_in_site_conflicts(repo):
    with pytest.raises(RoomNameTakenError):
        create(repo, RoleName.MANAGER, name="R1")


@pytest.mark.parametrize(
    "name,required,field",
    [("", 1, "name"), ("  ", 1, "name"), (None, 1, "name"), ("A", -1, "required_personal"),
     ("A", True, "required_personal"), ("A", "2", "required_personal")],
)
def test_command_validation(name, required, field):
    with pytest.raises(InvalidCommandError, match=field):
        CreateRoomCommand(make_principal(RoleName.MANAGER), name, required)
