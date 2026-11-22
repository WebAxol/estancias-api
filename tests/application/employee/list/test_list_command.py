import pytest

from src.application.employee.list.list_command import ListEmployeesCommand
from src.application.errors import InvalidCommandError
from tests.fakes import make_session


def test_defaults_to_no_subsidiary():
    assert ListEmployeesCommand(session=make_session()).subsidiary_id is None


def test_requires_session():
    with pytest.raises(InvalidCommandError, match="session"):
        ListEmployeesCommand(session=None)


@pytest.mark.parametrize("value", [0, -1, True, "1"])
def test_rejects_invalid_subsidiary_id(value):
    with pytest.raises(InvalidCommandError, match="subsidiary_id"):
        ListEmployeesCommand(session=make_session(), subsidiary_id=value)
