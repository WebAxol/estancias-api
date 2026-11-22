import dataclasses

import pytest

from src.application.errors import InvalidCommandError
from src.application.session.login.login_command import LoginCommand


def test_valid_command_keeps_values_as_given():
    command = LoginCommand(email=" Ana@Example.com ", password=" secret ")
    assert command.email == " Ana@Example.com "
    assert command.password == " secret "


@pytest.mark.parametrize("email", ["", "no-at-sign", None, 5])
def test_invalid_email_is_rejected(email):
    with pytest.raises(InvalidCommandError, match="email"):
        LoginCommand(email=email, password="secret")


@pytest.mark.parametrize("password", ["", None, 5])
def test_invalid_password_is_rejected(password):
    with pytest.raises(InvalidCommandError, match="password"):
        LoginCommand(email="ana@example.com", password=password)

def test_password_is_not_in_repr():
    assert "secret" not in repr(LoginCommand("ana@example.com", "secret"))


def test_command_is_immutable():
    command = LoginCommand("ana@example.com", "secret")
    with pytest.raises(dataclasses.FrozenInstanceError):
        command.email = "other@example.com"
