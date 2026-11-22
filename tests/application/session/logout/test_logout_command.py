import dataclasses

import pytest

from src.application.errors import InvalidCommandError
from src.application.session.logout.logout_command import LogoutCommand
from tests.fakes import make_session


def test_valid_command_holds_session():
    session = make_session()
    assert LogoutCommand(session=session).session is session


@pytest.mark.parametrize("session", [None, "token-1", {"token_id": "x"}])
def test_non_session_is_rejected(session):
    with pytest.raises(InvalidCommandError, match="session"):
        LogoutCommand(session=session)


def test_command_is_immutable():
    command = LogoutCommand(make_session())
    with pytest.raises(dataclasses.FrozenInstanceError):
        command.session = make_session(token_id="other")
