from datetime import date

import pytest

from src.application.capacitation.assign.assign_command import (
    AssignCapacitationCommand,
)
from src.application.capacitation.assign.assign_usecase import (
    AssignCapacitationUseCase,
)
from src.application.errors import (
    CapacitationAlreadyAssignedError,
    CapacitationNotFoundError,
    EmployeeNotFoundError,
)
from src.domain.errors import AccessDeniedError
from src.domain.models.employee import RecordMetadata
from src.domain.models.employee_capacitation import EmployeeCapacitation
from src.domain.models.role_name import RoleName
from tests.fakes import (
    NOW,
    FakeCapacitationRepository,
    FakeClock,
    FakeEmployeeCapacitationRepository,
    FakeEmployeeRepository,
    make_capacitation,
    make_employee,
    make_principal,
)

ALLOWED = [RoleName.COORDINATOR, RoleName.MANAGER]
DENIED = [RoleName.EMPLOYEE, RoleName.DIRECTOR]


def make_assignment(**overrides) -> EmployeeCapacitation:
    metadata = RecordMetadata(
        created_by=10, lastly_updated_by=10, created_at=NOW, lastly_updated_at=NOW
    )
    data = dict(employee_id=11, capacitation_id=3, metadata=metadata)
    data.update(overrides)
    return EmployeeCapacitation(**data)


@pytest.fixture
def assignments():
    return FakeEmployeeCapacitationRepository()


def build(assignments):
    employees = FakeEmployeeRepository(
        make_employee(id=10),
        make_employee(id=11, email="bob@example.com"),
        make_employee(id=12, email="eve@example.com", subsidiary_id=2),
    )
    capacitations = FakeCapacitationRepository(
        make_capacitation(id=3),
        make_capacitation(id=4, subsidiary_id=2),
        make_capacitation(id=5, subsidiary_id=0),
    )
    return AssignCapacitationUseCase(employees, capacitations, assignments, FakeClock())


@pytest.fixture
def usecase(assignments):
    return build(assignments)


def command(role=RoleName.MANAGER, capacitation_id=3, employee_id=11, **extra):
    return AssignCapacitationCommand(
        principal=make_principal(role),
        capacitation_id=capacitation_id,
        employee_id=employee_id,
        **extra,
    )


@pytest.mark.parametrize("role", ALLOWED)
def test_assigns_pending_capacitation_with_audit_trail(usecase, assignments, role):
    result = usecase.execute(command(role))
    assert result.id == 700
    assert (result.employee_id, result.capacitation_id) == (11, 3)
    assert result.is_pending and result.due_at is None
    assert result.accredited_at is None and result.expires_at is None
    assert result.metadata.created_by == 10
    assert result.metadata.created_at == NOW
    assert assignments.saved == [result]


def test_stores_the_optional_deadline(usecase):
    result = usecase.execute(command(due_at=date(2025, 3, 1)))
    assert result.due_at == date(2025, 3, 1)


def test_foundation_wide_course_can_be_assigned(usecase):
    assert usecase.execute(command(capacitation_id=5)).capacitation_id == 5


def test_caller_can_assign_to_self(usecase):
    assert usecase.execute(command(employee_id=10)).employee_id == 10


@pytest.mark.parametrize("role", DENIED)
def test_denied_role_gets_403_even_for_missing_targets(usecase, assignments, role):
    with pytest.raises(AccessDeniedError):
        usecase.execute(command(role, capacitation_id=99, employee_id=99))
    assert assignments.saved == []


@pytest.mark.parametrize("role", ALLOWED)
def test_employee_of_another_site_is_denied(usecase, assignments, role):
    with pytest.raises(AccessDeniedError):
        usecase.execute(command(role, employee_id=12))
    assert assignments.saved == []


@pytest.mark.parametrize("role", ALLOWED)
def test_course_of_another_site_is_denied(usecase, assignments, role):
    with pytest.raises(AccessDeniedError):
        usecase.execute(command(role, capacitation_id=4))
    assert assignments.saved == []


def test_unknown_employee_is_rejected(usecase, assignments):
    with pytest.raises(EmployeeNotFoundError):
        usecase.execute(command(employee_id=99))
    assert assignments.saved == []


def test_unknown_capacitation_is_rejected(usecase, assignments):
    with pytest.raises(CapacitationNotFoundError):
        usecase.execute(command(capacitation_id=99))
    assert assignments.saved == []


def test_pending_duplicate_is_a_conflict():
    assignments = FakeEmployeeCapacitationRepository(make_assignment())
    with pytest.raises(CapacitationAlreadyAssignedError):
        build(assignments).execute(command())
    assert assignments.saved == []


def test_can_assign_again_after_the_previous_one_was_completed():
    done = make_assignment(is_pending=False, accredited_at=NOW)
    assignments = FakeEmployeeCapacitationRepository(done)
    assert build(assignments).execute(command()).is_pending
    assert len(assignments.saved) == 1
