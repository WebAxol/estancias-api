from datetime import timedelta

import pytest

from src.application.employee.register.register_command import RegisterEmployeeCommand
from src.application.employee.register.register_usecase import RegisterEmployeeUseCase
from src.application.errors import (
    AuthenticationError,
    EmailAlreadyRegisteredError,
    EmployeeNotFoundError,
)
from tests.fakes import (
    NOW,
    FakeClock,
    FakeEmployeeRepository,
    FakePasswordHasher,
    FakeRevokedTokenCache,
    make_employee,
    make_session,
)


@pytest.fixture
def employees():
    return FakeEmployeeRepository(make_employee(id=10, subsidiary_id=7))


@pytest.fixture
def revoked():
    return FakeRevokedTokenCache()


@pytest.fixture
def usecase(employees, revoked):
    return RegisterEmployeeUseCase(
        employees, FakePasswordHasher(), revoked, FakeClock()
    )


def command(**overrides):
    data = dict(
        session=make_session(),
        name="Luis",
        email="luis@example.com",
        password="pw",
        role_id=3,
    )
    data.update(overrides)
    return RegisterEmployeeCommand(**data)


def test_inherits_operator_subsidiary(usecase, employees):
    result = usecase.execute(command())
    assert result.subsidiary_id == 7
    assert result.role_id == 3
    assert result.id is not None
    assert employees.saved == [result]


def test_explicit_subsidiary_overrides_inheritance(usecase):
    assert usecase.execute(command(subsidiary_id=9)).subsidiary_id == 9


def test_password_is_stored_hashed(usecase):
    assert usecase.execute(command()).password_hash == "hashed:pw"


def test_duplicate_email_is_rejected(usecase, employees):
    with pytest.raises(EmailAlreadyRegisteredError):
        usecase.execute(command(email="ana@example.com"))
    assert employees.saved == []


def test_expired_session_is_rejected(employees, revoked):
    clock = FakeClock(NOW + timedelta(hours=2))
    uc = RegisterEmployeeUseCase(employees, FakePasswordHasher(), revoked, clock)
    with pytest.raises(AuthenticationError):
        uc.execute(command())
    assert employees.saved == []


def test_revoked_session_is_rejected(usecase, employees, revoked):
    revoked.revoke("token-1", 1, NOW + timedelta(hours=1))
    with pytest.raises(AuthenticationError):
        usecase.execute(command())
    assert employees.saved == []


def test_unknown_operator_is_rejected(usecase):
    with pytest.raises(EmployeeNotFoundError):
        usecase.execute(command(session=make_session(employee_id=999)))
