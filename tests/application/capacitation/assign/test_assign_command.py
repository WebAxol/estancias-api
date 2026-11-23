import pytest

from src.application.capacitation.assign.assign_command import (
    AssignCapacitationCommand,
)
from src.application.errors import InvalidCommandError
from tests.fakes import make_session


def make_command(**overrides) -> AssignCapacitationCommand:
    data = dict(session=make_session(), capacitation_id=3, employee_id=11)
    data.update(overrides)
    return AssignCapacitationCommand(**data)


def test_valid_command():
    command = make_command()
    assert (command.capacitation_id, command.employee_id) == (3, 11)


@pytest.mark.parametrize(
    "overrides,field",
    [
        ({"session": None}, "session"),
        ({"capacitation_id": 0}, "capacitation_id"),
        ({"capacitation_id": None}, "capacitation_id"),
        ({"capacitation_id": "3"}, "capacitation_id"),
        ({"capacitation_id": True}, "capacitation_id"),
        ({"employee_id": -1}, "employee_id"),
        ({"employee_id": None}, "employee_id"),
        ({"employee_id": 1.5}, "employee_id"),
    ],
)
def test_invalid_command_names_the_field(overrides, field):
    with pytest.raises(InvalidCommandError, match=field):
        make_command(**overrides)
