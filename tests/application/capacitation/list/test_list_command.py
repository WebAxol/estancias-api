import pytest

from src.application.capacitation.list.list_command import ListCapacitationsCommand
from src.application.errors import InvalidCommandError
from tests.fakes import make_session


def test_accepts_session():
    session = make_session()
    assert ListCapacitationsCommand(session=session).session is session


def test_requires_session():
    with pytest.raises(InvalidCommandError, match="session"):
        ListCapacitationsCommand(session=None)
