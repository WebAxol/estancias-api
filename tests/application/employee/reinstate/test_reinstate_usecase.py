import pytest
from datetime import date
from src.application.employee.reinstate.reinstate_command import (
    ReinstateEmployeeCommand,
)
from src.application.employee.reinstate.reinstate_usecase import (
    ReinstateEmployeeUseCase,
)
from src.application.errors import EmployeeNotFoundError
from src.domain.errors import AccessDeniedError, InvalidEmployeeError
from src.domain.models.role_name import RoleName
from tests.fakes import FakeEmployeeRepository, make_employee, make_principal


@pytest.fixture
def usecase():
    employees = FakeEmployeeRepository(
        make_employee(
            id=10,
            email="employee@x.com",
            subsidiary_id=1,
            role_id=1,
            terminated_at=date(2024, 1, 1),
        ),
        make_employee(
            id=11,
            email="coordinator@x.com",
            subsidiary_id=1,
            role_id=2,
            terminated_at=date(2024, 1, 1),
        ),
        make_employee(
            id=12,
            email="manager@x.com",
            subsidiary_id=1,
            role_id=3,
            terminated_at=date(2024, 1, 1),
        ),
        make_employee(
            id=13,
            email="director@x.com",
            subsidiary_id=0,
            role_id=4,
            terminated_at=date(2024, 1, 1),
        ),
        make_employee(
            id=14,
            email="other@x.com",
            subsidiary_id=2,
            role_id=1,
            terminated_at=date(2024, 1, 1),
        ),
        make_employee(id=15, email="active@x.com", subsidiary_id=1, role_id=1),
    )
    return ReinstateEmployeeUseCase(employees)


def reinstate(usecase, role, employee_id):
    return usecase.execute(
        ReinstateEmployeeCommand(
            principal=make_principal(role),
            employee_id=employee_id,
        )
    )


def test_manager_reinstates_employee_in_own_site(usecase):
    view = reinstate(usecase, RoleName.MANAGER, 10)
    assert view.employee.terminated_at is None
    assert view.employee.termination_reason is None


def test_manager_reinstates_coordinator_in_own_site(usecase):
    view = reinstate(usecase, RoleName.MANAGER, 11)
    assert view.employee.terminated_at is None


def test_director_reinstates_manager(usecase):
    view = reinstate(usecase, RoleName.DIRECTOR, 12)
    assert view.employee.terminated_at is None


def test_director_reinstates_director(usecase):
    view = reinstate(usecase, RoleName.DIRECTOR, 13)
    assert view.employee.terminated_at is None


def test_manager_cannot_reinstate_manager(usecase):
    with pytest.raises(AccessDeniedError):
        reinstate(usecase, RoleName.MANAGER, 12)


def test_manager_cannot_reinstate_director(usecase):
    with pytest.raises(AccessDeniedError):
        reinstate(usecase, RoleName.MANAGER, 13)


def test_manager_cannot_reinstate_in_another_site(usecase):
    with pytest.raises(AccessDeniedError):
        reinstate(usecase, RoleName.MANAGER, 14)


def test_coordinator_cannot_reinstate(usecase):
    with pytest.raises(AccessDeniedError):
        reinstate(usecase, RoleName.COORDINATOR, 10)


def test_employee_cannot_reinstate(usecase):
    with pytest.raises(AccessDeniedError):
        reinstate(usecase, RoleName.EMPLOYEE, 10)


def test_missing_employee_is_not_found(usecase):
    with pytest.raises(EmployeeNotFoundError):
        reinstate(usecase, RoleName.MANAGER, 999)


def test_cannot_reinstate_active_employee(usecase):
    with pytest.raises(InvalidEmployeeError, match="not terminated"):
        reinstate(usecase, RoleName.MANAGER, 15)
