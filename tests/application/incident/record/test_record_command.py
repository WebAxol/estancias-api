from datetime import datetime, timezone
from uuid import uuid4

import pytest

from src.application.errors import InvalidCommandError
from src.application.incident.record.record_command import RecordIncidentCommand
from src.domain.models.role_name import RoleName
from tests.fakes import make_principal


def make_command(**overrides) -> RecordIncidentCommand:
    data = dict(
        principal=make_principal(RoleName.COORDINATOR),
        incident_type_id=2,
        employee_ids=[11, 12],
    )
    data.update(overrides)
    return RecordIncidentCommand(**data)


def test_valid_command():
    command = make_command()
    assert command.incident_type_id == 2
    assert command.employee_ids == [11, 12]
    assert command.description is None and command.client_uuid is None


def test_accepts_optional_fields():
    command = make_command(
        description="x" * 500,
        occurred_at=datetime(2025, 1, 1, tzinfo=timezone.utc),
        client_uuid=uuid4(),
    )
    assert len(command.description) == 500


def test_accepts_tuple_of_employee_ids():
    assert make_command(employee_ids=(11,)).employee_ids == (11,)


@pytest.mark.parametrize(
    "overrides,field",
    [
        ({"principal": None}, "principal"),
        ({"incident_type_id": 0}, "incident_type_id"),
        ({"incident_type_id": None}, "incident_type_id"),
        ({"incident_type_id": "2"}, "incident_type_id"),
        ({"incident_type_id": True}, "incident_type_id"),
        ({"employee_ids": []}, "employee_ids"),
        ({"employee_ids": None}, "employee_ids"),
        ({"employee_ids": 11}, "employee_ids"),
        ({"employee_ids": "11"}, "employee_ids"),
        ({"employee_ids": [11, 0]}, "employee_ids"),
        ({"employee_ids": [11, "12"]}, "employee_ids"),
        ({"employee_ids": [True]}, "employee_ids"),
        ({"employee_ids": [11, 11]}, "employee_ids"),
        ({"description": 5}, "description"),
        ({"description": "x" * 501}, "description"),
        ({"occurred_at": datetime(2025, 1, 1)}, "occurred_at"),
        ({"occurred_at": "2025-01-01"}, "occurred_at"),
        ({"client_uuid": "abc"}, "client_uuid"),
    ],
)
def test_invalid_command_names_the_field(overrides, field):
    with pytest.raises(InvalidCommandError, match=field):
        make_command(**overrides)
