import pytest
from src.application.employee.list.list_command import ListEmployeesCommand
from src.application.errors import InvalidCommandError
from src.domain.errors import InvalidPageError
from src.domain.models.role_name import RoleName
from tests.fakes import make_principal

P = make_principal(RoleName.MANAGER)


def test_defaults():
    command = ListEmployeesCommand(principal=P)
    assert command.subsidiary_id is None
    assert command.active is True
    assert (command.page.limit, command.page.offset) == (200, 0)


def test_requires_principal():
    with pytest.raises(InvalidCommandError, match="principal"):
        ListEmployeesCommand(principal=None)


@pytest.mark.parametrize("name", ["subsidiary_id", "room_id", "personnel_type_id", "role_id"])
@pytest.mark.parametrize("value", [0, -1, True, "1"])
def test_rejects_invalid_ids(name, value):
    with pytest.raises(InvalidCommandError, match=name):
        ListEmployeesCommand(principal=P, **{name: value})


def test_rejects_invalid_active():
    with pytest.raises(InvalidCommandError, match="active"):
        ListEmployeesCommand(principal=P, active="yes")


@pytest.mark.parametrize("field,value", [("limit", 0), ("limit", 1001), ("limit", "x"), ("offset", -1)])
def test_rejects_invalid_paging(field, value):
    with pytest.raises(InvalidPageError, match=field):
        ListEmployeesCommand(principal=P, **{field: value})
