import pytest

from src.application.errors import InvalidCommandError
from src.application.incident.list.list_command import ListIncidentsCommand
from tests.fakes import make_session


def test_valid_command():
    session = make_session()
    assert ListIncidentsCommand(session=session).session is session


def test_session_is_required():
    with pytest.raises(InvalidCommandError, match="session"):
        ListIncidentsCommand(session=None)
