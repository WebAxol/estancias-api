import pytest
from datetime import date
from src.application.employee.terminate.terminate_command import (
    TerminateEmployeeCommand,
)
from src.application.employee.terminate.terminate_usecase import (
    TerminateEmployeeUseCase,
)
from src.application.errors import EmployeeNotFoundError
from src.domain.errors import AccessDeniedError, InvalidEmployeeError
from src.domain.models.role_name import RoleName
from tests.fakes import FakeEmployeeRepository, make_employee, make_principal


@pytest.fixture
def usecase():
    employees = FakeEmployeeRepository(
        make_employee(id=10, email="employee@x.com", subsidiary_id=1, role_id=1),
        make_employee(id=11, email="coordinator@x.com", subsidiary_id=1, role_id=2),
        make_employee(id=12, email="manager@x.com", subsidiary_id=1, role_id=3),
        make_employee(id=13, email="director@x.com", subsidiary_id=0, role_id=4),
        make_employee(id=14, email="other@x.com", subsidiary_id=2, role_id=1),
    )
    return TerminateEmployeeUseCase(employees)


def terminate(usecase, role, employee_id, reason="Resignation", terminated_at=None):
    return usecase.execute(
        TerminateEmployeeCommand(
            principal=make_principal(role),
            employee_id=employee_id,
            reason=reason,
            terminated_at=terminated_at,
        )
    )


def test_manager_terminates_employee_in_own_site(usecase):
    view = terminate(usecase, RoleName.MANAGER, 10)
    assert view.employee.terminated_at is not None
    assert view.employee.termination_reason == "Resignation"


def test_manager_terminates_coordinator_in_own_site(usecase):
    view = terminate(usecase, RoleName.MANAGER, 11)
    assert view.employee.terminated_at is not None


def test_manager_terminates_with_specific_date(usecase):
    view = terminate(usecase, RoleName.MANAGER, 10, terminated_at=date(2024, 1, 15))
    assert view.employee.terminated_at == date(2024, 1, 15)


def test_director_terminates_manager(usecase):
    view = terminate(usecase, RoleName.DIRECTOR, 12)
    assert view.employee.terminated_at is not None


def test_director_terminates_director(usecase):
    view = terminate(usecase, RoleName.DIRECTOR, 13)
    assert view.employee.terminated_at is not None


def test_manager_cannot_terminate_manager(usecase):
    with pytest.raises(AccessDeniedError):
        terminate(usecase, RoleName.MANAGER, 12)


def test_manager_cannot_terminate_director(usecase):
    with pytest.raises(AccessDeniedError):
        terminate(usecase, RoleName.MANAGER, 13)


def test_manager_cannot_terminate_in_another_site(usecase):
    with pytest.raises(AccessDeniedError):
        terminate(usecase, RoleName.MANAGER, 14)


def test_coordinator_cannot_terminate(usecase):
    with pytest.raises(AccessDeniedError):
        terminate(usecase, RoleName.COORDINATOR, 10)


def test_employee_cannot_terminate(usecase):
    with pytest.raises(AccessDeniedError):
        terminate(usecase, RoleName.EMPLOYEE, 10)


def test_missing_employee_is_not_found(usecase):
    with pytest.raises(EmployeeNotFoundError):
        terminate(usecase, RoleName.MANAGER, 999)


def test_cannot_terminate_already_terminated(usecase):
    # First termination succeeds
    terminate(usecase, RoleName.MANAGER, 10)
    # Second termination fails
    with pytest.raises(InvalidEmployeeError, match="already terminated"):
        terminate(usecase, RoleName.MANAGER, 10)
