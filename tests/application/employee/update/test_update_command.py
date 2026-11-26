import pytest
from src.application.employee.update.update_command import UpdateEmployeeCommand
from src.application.errors import InvalidCommandError
from src.domain.models.role_name import RoleName
from tests.fakes import make_principal


def test_valid_command_with_one_field():
    command = UpdateEmployeeCommand(
        principal=make_principal(RoleName.MANAGER),
        employee_id=10,
        name="New Name",
    )
    assert command.name == "New Name"
    assert command.role_id is None


def test_valid_command_with_all_fields():
    command = UpdateEmployeeCommand(
        principal=make_principal(RoleName.DIRECTOR),
        employee_id=10,
        name="New Name",
        personnel_type_id=2,
        room_id=5,
        schedule_id=3,
        role_id=2,
        subsidiary_id=4,
    )
    assert command.name == "New Name"
    assert command.personnel_type_id == 2
    assert command.room_id == 5
    assert command.schedule_id == 3
    assert command.role_id == 2
    assert command.subsidiary_id == 4


def test_command_requires_at_least_one_field():
    with pytest.raises(InvalidCommandError, match="at least one field"):
        UpdateEmployeeCommand(
            principal=make_principal(RoleName.MANAGER),
            employee_id=10,
        )


@pytest.mark.parametrize("value", [0, -1, "10", True])
def test_command_rejects_invalid_employee_id(value):
    with pytest.raises(InvalidCommandError, match="employee_id"):
        UpdateEmployeeCommand(
            principal=make_principal(RoleName.MANAGER),
            employee_id=value,
            name="Test",
        )


@pytest.mark.parametrize(
    "field,value",
    [
        ("personnel_type_id", 0),
        ("personnel_type_id", -1),
        ("personnel_type_id", "1"),
        ("personnel_type_id", True),
        ("room_id", 0),
        ("room_id", -1),
        ("schedule_id", 0),
        ("role_id", 0),
        ("subsidiary_id", 0),
    ],
)
def test_command_rejects_invalid_id_fields(field, value):
    with pytest.raises(InvalidCommandError, match=field):
        UpdateEmployeeCommand(
            principal=make_principal(RoleName.MANAGER),
            employee_id=10,
            **{field: value},
        )


def test_command_requires_principal():
    with pytest.raises(InvalidCommandError, match="principal"):
        UpdateEmployeeCommand(
            principal=None,
            employee_id=10,
            name="Test",
        )


def test_command_rejects_invalid_name():
    with pytest.raises(InvalidCommandError, match="name"):
        UpdateEmployeeCommand(
            principal=make_principal(RoleName.MANAGER),
            employee_id=10,
            name=123,
        )
