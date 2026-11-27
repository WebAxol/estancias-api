import pytest

from src.application.capacitation.list.list_command import ListCapacitationsCommand
from src.application.errors import InvalidCommandError
from tests.fakes import make_principal


def test_accepts_principal_and_optional_site():
    principal = make_principal()
    command = ListCapacitationsCommand(principal=principal, subsidiary_id=0)
    assert command.principal is principal
    assert command.subsidiary_id == 0


def test_requires_principal():
    with pytest.raises(InvalidCommandError, match="principal"):
        ListCapacitationsCommand(principal=None)


@pytest.mark.parametrize("value", [-1, True, "1"])
def test_rejects_invalid_site(value):
    with pytest.raises(InvalidCommandError, match="subsidiary_id"):
        ListCapacitationsCommand(principal=make_principal(), subsidiary_id=value)
