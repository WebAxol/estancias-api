import pytest
from datetime import date
from src.application.employee.terminate.terminate_command import (
    TerminateEmployeeCommand,
)
from src.application.errors import InvalidCommandError
from tests.fakes import make_principal


def test_valid_command():
    cmd = TerminateEmployeeCommand(
        principal=make_principal(),
        employee_id=1,
        reason="Resignation",
    )
    assert cmd.employee_id == 1
    assert cmd.reason == "Resignation"
    assert cmd.terminated_at is None


def test_valid_command_with_date():
    cmd = TerminateEmployeeCommand(
        principal=make_principal(),
        employee_id=1,
        reason="Resignation",
        terminated_at=date(2024, 1, 15),
    )
    assert cmd.terminated_at == date(2024, 1, 15)


def test_missing_principal():
    with pytest.raises(InvalidCommandError, match="principal is required"):
        TerminateEmployeeCommand(principal=None, employee_id=1, reason="test")


def test_invalid_employee_id():
    with pytest.raises(InvalidCommandError, match="employee_id must be a positive integer"):
        TerminateEmployeeCommand(
            principal=make_principal(), employee_id=0, reason="test"
        )
    with pytest.raises(InvalidCommandError, match="employee_id must be a positive integer"):
        TerminateEmployeeCommand(
            principal=make_principal(), employee_id=-1, reason="test"
        )


def test_missing_reason():
    with pytest.raises(InvalidCommandError, match="reason must be a non-empty string"):
        TerminateEmployeeCommand(principal=make_principal(), employee_id=1, reason="")


def test_blank_reason():
    with pytest.raises(InvalidCommandError, match="reason must be a non-empty string"):
        TerminateEmployeeCommand(
            principal=make_principal(), employee_id=1, reason="   "
        )


def test_reason_too_long():
    with pytest.raises(InvalidCommandError, match="reason must be at most 255 characters"):
        TerminateEmployeeCommand(
            principal=make_principal(), employee_id=1, reason="x" * 256
        )


def test_invalid_terminated_at():
    with pytest.raises(InvalidCommandError, match="terminated_at must be a date"):
        TerminateEmployeeCommand(
            principal=make_principal(), employee_id=1, reason="test", terminated_at="2024-01-01"
        )
