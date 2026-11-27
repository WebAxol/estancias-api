import pytest
from src.application.employee.reinstate.reinstate_command import (
    ReinstateEmployeeCommand,
)
from src.application.errors import InvalidCommandError
from tests.fakes import make_principal


def test_valid_command():
    cmd = ReinstateEmployeeCommand(
        principal=make_principal(),
        employee_id=1,
    )
    assert cmd.employee_id == 1


def test_missing_principal():
    with pytest.raises(InvalidCommandError, match="principal is required"):
        ReinstateEmployeeCommand(principal=None, employee_id=1)


def test_invalid_employee_id():
    with pytest.raises(InvalidCommandError, match="employee_id must be a positive integer"):
        ReinstateEmployeeCommand(principal=make_principal(), employee_id=0)
    with pytest.raises(InvalidCommandError, match="employee_id must be a positive integer"):
        ReinstateEmployeeCommand(principal=make_principal(), employee_id=-1)
