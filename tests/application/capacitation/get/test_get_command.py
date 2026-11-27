import pytest

from src.application.capacitation.get.get_command import GetCapacitationCommand
from src.application.errors import InvalidCommandError
from tests.fakes import make_principal


def test_requires_principal():
    with pytest.raises(InvalidCommandError, match="principal"):
        GetCapacitationCommand(principal=None, capacitation_id=1)


@pytest.mark.parametrize("value", [0, -1, True, "1", None])
def test_rejects_invalid_id(value):
    with pytest.raises(InvalidCommandError, match="capacitation_id"):
        GetCapacitationCommand(principal=make_principal(), capacitation_id=value)
