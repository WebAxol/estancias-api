import pytest
from src.application.employee.password.change.change_command import (
    ChangePasswordCommand,
)
from src.application.errors import InvalidCommandError
from tests.fakes import make_principal


def test_valid_command_hides_passwords_in_repr():
    command = ChangePasswordCommand(make_principal(), "oldsecret", "newsecret1")
    assert "oldsecret" not in repr(command)
    assert "newsecret1" not in repr(command)


@pytest.mark.parametrize("current", [None, "", 5])
def test_current_password_required(current):
    with pytest.raises(InvalidCommandError, match="current_password"):
        ChangePasswordCommand(make_principal(), current, "newsecret1")


@pytest.mark.parametrize("new", [None, "", "short12", 12345678])
def test_new_password_needs_8_characters(new):
    with pytest.raises(InvalidCommandError, match="new_password"):
        ChangePasswordCommand(make_principal(), "secret", new)


def test_new_password_of_exactly_8_characters_is_accepted():
    ChangePasswordCommand(make_principal(), "secret", "12345678")


def test_principal_required():
    with pytest.raises(InvalidCommandError, match="principal"):
        ChangePasswordCommand(None, "secret", "newsecret1")
