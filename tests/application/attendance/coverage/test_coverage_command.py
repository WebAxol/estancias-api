from datetime import date, datetime

import pytest

from src.application.attendance.coverage.coverage_command import CoverageCommand
from src.application.errors import InvalidCommandError
from tests.fakes import make_principal


def test_defaults_are_valid():
    CoverageCommand(make_principal())


@pytest.mark.parametrize(
    "fields",
    [{"date": datetime(2025, 1, 1)}, {"date": "2025-01-01"}, {"subsidiary_id": 0}, {"subsidiary_id": True}],
)
def test_invalid_fields_are_rejected(fields):
    with pytest.raises(InvalidCommandError):
        CoverageCommand(make_principal(), **fields)


def test_principal_is_required():
    with pytest.raises(InvalidCommandError):
        CoverageCommand(None, date=date(2025, 1, 1))
