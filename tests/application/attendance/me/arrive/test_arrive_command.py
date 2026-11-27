from datetime import datetime

import pytest

from src.application.attendance.me.arrive.arrive_command import ArriveSelfCommand
from src.application.errors import InvalidCommandError
from tests.fakes import make_principal


def test_defaults_are_empty():
    command = ArriveSelfCommand(make_principal())
    assert command.occurred_at is None and command.client_uuid is None


def test_requires_principal():
    with pytest.raises(InvalidCommandError, match="principal"):
        ArriveSelfCommand(None)


def test_rejects_naive_occurred_at():
    with pytest.raises(InvalidCommandError, match="occurred_at"):
        ArriveSelfCommand(make_principal(), occurred_at=datetime(2025, 1, 1))


def test_rejects_non_uuid_client_uuid():
    with pytest.raises(InvalidCommandError, match="client_uuid"):
        ArriveSelfCommand(make_principal(), client_uuid="abc")
