import pytest

from src.application.employee.register.register_command import RegisterEmployeeCommand
from src.application.errors import InvalidCommandError
from tests.fakes import make_session


def make_command(**overrides) -> RegisterEmployeeCommand:
    data = dict(
        session=make_session(),
        name="Luis",
        email="luis@example.com",
        password="pw",
        role_id=3,
    )
    data.update(overrides)
    return RegisterEmployeeCommand(**data)


def test_valid_command_defaults_subsidiary_to_none():
    assert make_command().subsidiary_id is None


@pytest.mark.parametrize(
    "overrides",
    [
        {"session": None},
        {"name": "  "},
        {"email": "nope"},
        {"password": ""},
        {"role_id": 0},
        {"role_id": True},
        {"subsidiary_id": -1},
    ],
)
def test_invalid_fields_are_rejected(overrides):
    with pytest.raises(InvalidCommandError):
        make_command(**overrides)


def test_password_is_not_in_repr():
    assert "pw" not in repr(make_command(password="supersecret"))
