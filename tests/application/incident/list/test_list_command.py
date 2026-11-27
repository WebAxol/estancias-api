from datetime import date, datetime

import pytest

from src.application.errors import InvalidCommandError
from src.application.incident.list.list_command import ListIncidentsCommand
from src.domain.errors import InvalidPageError
from src.domain.models.role_name import RoleName
from tests.fakes import make_principal

P = make_principal(RoleName.MANAGER)


def test_defaults():
    command = ListIncidentsCommand(principal=P)
    assert (command.page.limit, command.page.offset) == (200, 0)


def test_accepts_all_filters():
    command = ListIncidentsCommand(
        principal=P, subsidiary_id=1, registered_by=2, employee_id=3,
        incident_type_id=4, date_from=date(2025, 1, 1), date_to=date(2025, 1, 31),
        limit=10, offset=5,
    )
    assert command.page.limit == 10


@pytest.mark.parametrize(
    "overrides,field",
    [
        ({"principal": None}, "principal"),
        ({"subsidiary_id": 0}, "subsidiary_id"),
        ({"registered_by": "1"}, "registered_by"),
        ({"employee_id": True}, "employee_id"),
        ({"incident_type_id": -1}, "incident_type_id"),
        ({"date_from": "2025-01-01"}, "date_from"),
        ({"date_to": datetime(2025, 1, 1)}, "date_to"),
        (
            {"date_from": date(2025, 2, 1), "date_to": date(2025, 1, 1)},
            "date_to",
        ),
    ],
)
def test_invalid_command_names_the_field(overrides, field):
    data = {"principal": P, **overrides}
    with pytest.raises(InvalidCommandError, match=field):
        ListIncidentsCommand(**data)


@pytest.mark.parametrize("limit,offset", [(0, 0), (1001, 0), (10, -1), ("5", 0)])
def test_invalid_page_is_rejected(limit, offset):
    with pytest.raises(InvalidPageError):
        ListIncidentsCommand(principal=P, limit=limit, offset=offset)
