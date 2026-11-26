from datetime import date

import pytest

from src.application.employee.register.register_command import RegisterEmployeeCommand
from src.application.errors import InvalidCommandError
from tests.fakes import make_principal


def make_command(**overrides) -> RegisterEmployeeCommand:
    data = dict(
        principal=make_principal(),
        name="Luis",
        email="luis@example.com",
        password="pw",
        role_id=3,
        personnel_type_id=1,
    )
    data.update(overrides)
    return RegisterEmployeeCommand(**data)


def test_valid_command_has_optional_fields_unset():
    command = make_command()
    assert command.subsidiary_id is None
    assert command.room_id is None
    assert command.schedule_id is None
    assert command.hired_at is None


def test_optional_fields_are_accepted():
    command = make_command(room_id=2, schedule_id=3, hired_at=date(2025, 1, 1))
    assert (command.room_id, command.schedule_id) == (2, 3)


@pytest.mark.parametrize(
    "overrides",
    [
        {"principal": None},
        {"name": "  "},
        {"email": "nope"},
        {"password": ""},
        {"role_id": 0},
        {"role_id": True},
        {"personnel_type_id": None},
        {"personnel_type_id": 0},
        {"subsidiary_id": -1},
        {"room_id": 0},
        {"schedule_id": "x"},
        {"hired_at": "2025-01-01"},
    ],
)
def test_invalid_fields_are_rejected(overrides):
    with pytest.raises(InvalidCommandError):
        make_command(**overrides)


def test_password_is_not_in_repr():
    assert "pw" not in repr(make_command(password="supersecret"))
