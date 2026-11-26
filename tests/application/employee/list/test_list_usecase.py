from datetime import timedelta

import pytest

from src.application.employee.list.list_command import ListEmployeesCommand
from src.application.employee.list.list_usecase import ListEmployeesUseCase
from src.application.errors import AuthenticationError, EmployeeNotFoundError
from tests.fakes import (
    NOW,
    FakeClock,
    FakeEmployeeRepository,
    FakeRevokedTokenCache,
    make_employee,
    make_session,
)


@pytest.fixture
def revoked():
    return FakeRevokedTokenCache()


@pytest.fixture
def usecase(revoked):
    employees = FakeEmployeeRepository(
        make_employee(id=10, email="a@x.com", subsidiary_id=7),
        make_employee(id=11, email="b@x.com", subsidiary_id=7),
        make_employee(id=12, email="c@x.com", subsidiary_id=8),
    )
    return ListEmployeesUseCase(employees, revoked, FakeClock())


def test_lists_callers_subsidiary_by_default(usecase):
    result = usecase.execute(ListEmployeesCommand(session=make_session()))
    assert sorted(e.id for e in result) == [10, 11]


def test_lists_requested_subsidiary(usecase):
    result = usecase.execute(
        ListEmployeesCommand(session=make_session(), subsidiary_id=8)
    )
    assert [e.id for e in result] == [12]


def test_empty_subsidiary_returns_empty_list(usecase):
    command = ListEmployeesCommand(session=make_session(), subsidiary_id=99)
    assert usecase.execute(command) == []


def test_expired_session(usecase):
    session = make_session(
        issued_at=NOW - timedelta(hours=2), expires_at=NOW - timedelta(hours=1)
    )
    with pytest.raises(AuthenticationError):
        usecase.execute(ListEmployeesCommand(session=session))


def test_revoked_session(usecase, revoked):
    revoked.revoke("token-1", 1, NOW + timedelta(hours=1))
    with pytest.raises(AuthenticationError):
        usecase.execute(ListEmployeesCommand(session=make_session()))


def test_unknown_caller(usecase):
    with pytest.raises(EmployeeNotFoundError):
        usecase.execute(ListEmployeesCommand(session=make_session(employee_id=999)))
