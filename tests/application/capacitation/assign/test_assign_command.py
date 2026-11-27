from datetime import date, datetime

import pytest

from src.application.capacitation.assign.assign_command import (
    AssignCapacitationCommand,
)
from src.application.errors import InvalidCommandError
from tests.fakes import make_principal


def make_command(**overrides) -> AssignCapacitationCommand:
    data = dict(principal=make_principal(), capacitation_id=3, employee_id=11)
    data.update(overrides)
    return AssignCapacitationCommand(**data)


def test_valid_command():
    command = make_command(due_at=date(2025, 3, 1))
    assert (command.capacitation_id, command.employee_id) == (3, 11)
    assert command.due_at == date(2025, 3, 1)


def test_due_at_is_optional():
    assert make_command().due_at is None


@pytest.mark.parametrize(
    "overrides,field",
    [
        ({"principal": None}, "principal"),
        ({"capacitation_id": 0}, "capacitation_id"),
        ({"capacitation_id": None}, "capacitation_id"),
        ({"capacitation_id": "3"}, "capacitation_id"),
        ({"capacitation_id": True}, "capacitation_id"),
        ({"employee_id": -1}, "employee_id"),
        ({"employee_id": None}, "employee_id"),
        ({"employee_id": 1.5}, "employee_id"),
        ({"due_at": "2025-03-01"}, "due_at"),
        ({"due_at": datetime(2025, 3, 1)}, "due_at"),
    ],
)
def test_invalid_command_names_the_field(overrides, field):
    with pytest.raises(InvalidCommandError, match=field):
        make_command(**overrides)
