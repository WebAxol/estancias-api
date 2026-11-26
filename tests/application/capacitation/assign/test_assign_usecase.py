from datetime import timedelta

import pytest

from src.application.capacitation.assign.assign_command import (
    AssignCapacitationCommand,
)
from src.application.capacitation.assign.assign_usecase import (
    AssignCapacitationUseCase,
)
from src.application.errors import (
    AuthenticationError,
    CapacitationAlreadyAssignedError,
    CapacitationNotFoundError,
    EmployeeNotFoundError,
    ForbiddenError,
)
from src.domain.models.employee import RecordMetadata
from src.domain.models.employee_capacitation import EmployeeCapacitation
from tests.fakes import (
    NOW,
    FakeCapacitationRepository,
    FakeClock,
    FakeEmployeeCapacitationRepository,
    FakeEmployeeRepository,
    FakeRevokedTokenCache,
    make_capacitation,
    make_employee,
    make_session,
)


def make_assignment(**overrides) -> EmployeeCapacitation:
    metadata = RecordMetadata(
        created_by=10, lastly_updated_by=10, created_at=NOW, lastly_updated_at=NOW
    )
    data = dict(employee_id=11, capacitation_id=3, metadata=metadata)
    data.update(overrides)
    return EmployeeCapacitation(**data)


@pytest.fixture
def revoked():
    return FakeRevokedTokenCache()


@pytest.fixture
def assignments():
    return FakeEmployeeCapacitationRepository()


def build(revoked, assignments):
    employees = FakeEmployeeRepository(
        make_employee(id=10),
        make_employee(id=11, email="bob@example.com"),
        make_employee(id=12, email="eve@example.com", subsidiary_id=2),
    )
    capacitations = FakeCapacitationRepository(make_capacitation(id=3))
    return AssignCapacitationUseCase(
        employees, capacitations, assignments, revoked, FakeClock()
    )


@pytest.fixture
def usecase(revoked, assignments):
    return build(revoked, assignments)


def command(session=None, capacitation_id=3, employee_id=11):
    return AssignCapacitationCommand(
        session=session or make_session(),
        capacitation_id=capacitation_id,
        employee_id=employee_id,
    )


def test_assigns_pending_capacitation_with_audit_trail(usecase, assignments):
    result = usecase.execute(command())
    assert result.id == 700
    assert (result.employee_id, result.capacitation_id) == (11, 3)
    assert result.is_pending
    assert result.accredited_at is None and result.expires_at is None
    assert result.metadata.created_by == 10
    assert result.metadata.created_at == NOW
    assert assignments.saved == [result]


def test_caller_can_assign_to_self(usecase):
    assert usecase.execute(command(employee_id=10)).employee_id == 10


def test_employee_of_another_subsidiary_is_forbidden(usecase, assignments):
    with pytest.raises(ForbiddenError):
        usecase.execute(command(employee_id=12))
    assert assignments.saved == []


def test_unknown_employee_is_rejected(usecase, assignments):
    with pytest.raises(EmployeeNotFoundError):
        usecase.execute(command(employee_id=99))
    assert assignments.saved == []


def test_unknown_capacitation_is_rejected(usecase, assignments):
    with pytest.raises(CapacitationNotFoundError):
        usecase.execute(command(capacitation_id=99))
    assert assignments.saved == []


def test_pending_duplicate_is_a_conflict(revoked):
    assignments = FakeEmployeeCapacitationRepository(make_assignment())
    with pytest.raises(CapacitationAlreadyAssignedError):
        build(revoked, assignments).execute(command())
    assert assignments.saved == []


def test_can_assign_again_after_the_previous_one_was_completed(revoked):
    done = make_assignment(is_pending=False, accredited_at=NOW)
    assignments = FakeEmployeeCapacitationRepository(done)
    assert build(revoked, assignments).execute(command()).is_pending
    assert len(assignments.saved) == 1


def test_expired_session_is_rejected(usecase, assignments):
    session = make_session(
        issued_at=NOW - timedelta(hours=2), expires_at=NOW - timedelta(hours=1)
    )
    with pytest.raises(AuthenticationError):
        usecase.execute(command(session))
    assert assignments.saved == []


def test_revoked_session_is_rejected(usecase, revoked, assignments):
    revoked.revoke("token-1", 1, NOW + timedelta(hours=1))
    with pytest.raises(AuthenticationError):
        usecase.execute(command())
    assert assignments.saved == []


def test_unknown_caller_is_rejected(usecase, assignments):
    with pytest.raises(EmployeeNotFoundError):
        usecase.execute(command(make_session(employee_id=99)))
    assert assignments.saved == []
