from datetime import timedelta

import pytest

from src.application.capacitation.create.create_command import (
    CreateCapacitationCommand,
)
from src.application.capacitation.create.create_usecase import (
    CreateCapacitationUseCase,
)
from src.application.errors import AuthenticationError, EmployeeNotFoundError
from tests.fakes import (
    NOW,
    FakeCapacitationRepository,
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
def capacitations():
    return FakeCapacitationRepository()


@pytest.fixture
def usecase(revoked, capacitations):
    employees = FakeEmployeeRepository(make_employee(id=10))
    return CreateCapacitationUseCase(employees, capacitations, revoked, FakeClock())


def command(session=None):
    return CreateCapacitationCommand(
        session=session or make_session(),
        name="Fire safety",
        description="Annual course",
    )


def test_creates_capacitation_with_audit_trail(usecase, capacitations):
    result = usecase.execute(command())

    assert result.id == 300
    assert (result.name, result.description) == ("Fire safety", "Annual course")
    assert result.metadata.created_by == 10
    assert result.metadata.lastly_updated_by == 10
    assert result.metadata.created_at == NOW
    assert capacitations.saved == [result]


def test_expired_session_is_rejected(usecase, capacitations):
    session = make_session(
        issued_at=NOW - timedelta(hours=2), expires_at=NOW - timedelta(hours=1)
    )
    with pytest.raises(AuthenticationError):
        usecase.execute(command(session))
    assert capacitations.saved == []


def test_revoked_session_is_rejected(usecase, revoked, capacitations):
    revoked.revoke("token-1", 1, NOW + timedelta(hours=1))
    with pytest.raises(AuthenticationError):
        usecase.execute(command())
    assert capacitations.saved == []


def test_unknown_caller_is_rejected(usecase, capacitations):
    with pytest.raises(EmployeeNotFoundError):
        usecase.execute(command(make_session(employee_id=99)))
    assert capacitations.saved == []
