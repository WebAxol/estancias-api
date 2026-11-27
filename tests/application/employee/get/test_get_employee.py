import pytest
from src.application.employee.get.get_command import GetEmployeeCommand
from src.application.employee.get.get_usecase import GetEmployeeUseCase
from src.application.errors import EmployeeNotFoundError, InvalidCommandError
from src.domain.errors import AccessDeniedError
from src.domain.models.role_name import RoleName
from tests.fakes import FakeEmployeeRepository, make_employee, make_principal


@pytest.fixture
def usecase():
    return GetEmployeeUseCase(
        FakeEmployeeRepository(
            make_employee(id=10, email="a@x.com", subsidiary_id=1),
            make_employee(id=12, email="c@x.com", subsidiary_id=2),
        )
    )


def get(usecase, role, employee_id):
    return usecase.execute(
        GetEmployeeCommand(principal=make_principal(role), employee_id=employee_id)
    )


@pytest.mark.parametrize("role", [RoleName.MANAGER, RoleName.COORDINATOR])
def test_local_caller_reads_own_site(usecase, role):
    assert get(usecase, role, 10).employee.id == 10


@pytest.mark.parametrize("role", [RoleName.MANAGER, RoleName.COORDINATOR])
def test_local_caller_denied_for_another_site(usecase, role):
    with pytest.raises(AccessDeniedError):
        get(usecase, role, 12)


def test_director_reads_any_site(usecase):
    assert get(usecase, RoleName.DIRECTOR, 12).employee.id == 12


def test_employee_role_denied_even_for_missing_id(usecase):
    with pytest.raises(AccessDeniedError):
        get(usecase, RoleName.EMPLOYEE, 999)


def test_missing_employee_is_not_found(usecase):
    with pytest.raises(EmployeeNotFoundError):
        get(usecase, RoleName.MANAGER, 999)


@pytest.mark.parametrize("value", [0, -1, True, "1"])
def test_command_rejects_invalid_id(value):
    with pytest.raises(InvalidCommandError, match="employee_id"):
        GetEmployeeCommand(principal=make_principal(RoleName.MANAGER), employee_id=value)
