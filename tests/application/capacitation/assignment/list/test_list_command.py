import pytest

from src.application.capacitation.assignment.list.list_command import (
    ListAssignmentsCommand,
)
from src.application.errors import InvalidCommandError
from src.domain.errors import InvalidPageError
from tests.fakes import make_principal


def make_command(**overrides) -> ListAssignmentsCommand:
    data = dict(principal=make_principal())
    data.update(overrides)
    return ListAssignmentsCommand(**data)


def test_defaults():
    command = make_command()
    assert (command.limit, command.offset) == (200, 0)
    assert command.is_pending is None and command.overdue is None


@pytest.mark.parametrize(
    "overrides,field",
    [
        ({"principal": None}, "principal"),
        ({"subsidiary_id": "1"}, "subsidiary_id"),
        ({"subsidiary_id": -1}, "subsidiary_id"),
        ({"capacitation_id": 0}, "capacitation_id"),
        ({"employee_id": True}, "employee_id"),
        ({"is_pending": "yes"}, "is_pending"),
        ({"overdue": 1}, "overdue"),
    ],
)
def test_invalid_command_names_the_field(overrides, field):
    with pytest.raises(InvalidCommandError, match=field):
        make_command(**overrides)


def test_invalid_page_is_rejected():
    with pytest.raises(InvalidPageError):
        make_command(limit=0)
