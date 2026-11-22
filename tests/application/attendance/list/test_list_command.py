import pytest

from src.application.attendance.list.list_command import ListAttendanceCommand
from src.application.errors import InvalidCommandError
from tests.fakes import make_session


def test_accepts_session():
    session = make_session()
    assert ListAttendanceCommand(session=session).session is session


def test_requires_session():
    with pytest.raises(InvalidCommandError, match="session"):
        ListAttendanceCommand(session=None)
