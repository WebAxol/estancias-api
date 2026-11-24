import pytest

from src.application.errors import InvalidCommandError
from src.application.incident.record.record_command import RecordIncidentCommand
from tests.fakes import make_session


def make_command(**overrides) -> RecordIncidentCommand:
    data = dict(session=make_session(), incident_type_id=2, employee_ids=[11, 12])
    data.update(overrides)
    return RecordIncidentCommand(**data)


def test_valid_command():
    command = make_command()
    assert command.incident_type_id == 2
    assert command.employee_ids == [11, 12]


def test_accepts_tuple_of_employee_ids():
    assert make_command(employee_ids=(11,)).employee_ids == (11,)


@pytest.mark.parametrize(
    "overrides,field",
    [
        ({"session": None}, "session"),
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
    ],
)
def test_invalid_command_names_the_field(overrides, field):
    with pytest.raises(InvalidCommandError, match=field):
        make_command(**overrides)
