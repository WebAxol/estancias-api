from datetime import datetime

import pytest

from src.application.attendance.me.exit.exit_command import ExitSelfCommand
from src.application.errors import InvalidCommandError
from tests.fakes import make_principal


def test_requires_principal():
    with pytest.raises(InvalidCommandError, match="principal"):
        ExitSelfCommand(None)


def test_rejects_naive_occurred_at():
    with pytest.raises(InvalidCommandError, match="occurred_at"):
        ExitSelfCommand(make_principal(), occurred_at=datetime(2025, 1, 1))
