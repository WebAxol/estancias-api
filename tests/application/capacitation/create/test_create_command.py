import pytest

from src.application.capacitation.create.create_command import (
    CreateCapacitationCommand,
)
from src.application.errors import InvalidCommandError
from tests.fakes import make_session


def make_command(**overrides) -> CreateCapacitationCommand:
    data = dict(session=make_session(), name="Fire safety", description="Annual course")
    data.update(overrides)
    return CreateCapacitationCommand(**data)


def test_valid_command():
    command = make_command()
    assert command.name == "Fire safety"
    assert command.description == "Annual course"


def test_limits_are_inclusive():
    make_command(name="a" * 100, description="b" * 255)


@pytest.mark.parametrize(
    "overrides,field",
    [
        ({"session": None}, "session"),
        ({"name": "  "}, "name"),
        ({"name": None}, "name"),
        ({"name": "a" * 101}, "name"),
        ({"description": ""}, "description"),
        ({"description": None}, "description"),
        ({"description": "b" * 256}, "description"),
    ],
)
def test_invalid_command_names_the_field(overrides, field):
    with pytest.raises(InvalidCommandError, match=field):
        make_command(**overrides)
