from datetime import date, datetime

import pytest

from src.application.capacitation.create.create_command import (
    CreateCapacitationCommand,
)
from src.application.errors import InvalidCommandError
from tests.fakes import make_principal


def make_command(**overrides) -> CreateCapacitationCommand:
    data = dict(
        principal=make_principal(), name="Fire safety", description="Annual course"
    )
    data.update(overrides)
    return CreateCapacitationCommand(**data)


def test_valid_command():
    command = make_command()
    assert command.name == "Fire safety"
    assert command.description == "Annual course"
    assert (command.starts_at, command.due_at, command.subsidiary_id) == (None, None, None)


def test_limits_are_inclusive_and_same_day_dates_are_valid():
    make_command(name="a" * 100, description="b" * 255)
    make_command(starts_at=date(2025, 1, 1), due_at=date(2025, 1, 1), subsidiary_id=0)


@pytest.mark.parametrize(
    "overrides,field",
    [
        ({"principal": None}, "principal"),
        ({"name": "  "}, "name"),
        ({"name": None}, "name"),
        ({"name": "a" * 101}, "name"),
        ({"description": ""}, "description"),
        ({"description": None}, "description"),
        ({"description": "b" * 256}, "description"),
        ({"starts_at": "2025-01-01"}, "starts_at"),
        ({"due_at": datetime(2025, 1, 1)}, "due_at"),
        ({"starts_at": date(2025, 2, 1), "due_at": date(2025, 1, 1)}, "due_at"),
        ({"subsidiary_id": -1}, "subsidiary_id"),
        ({"subsidiary_id": True}, "subsidiary_id"),
        ({"subsidiary_id": "1"}, "subsidiary_id"),
    ],
)
def test_invalid_command_names_the_field(overrides, field):
    with pytest.raises(InvalidCommandError, match=field):
        make_command(**overrides)
