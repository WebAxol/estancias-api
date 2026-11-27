from datetime import date

import pytest

from src.application.capacitation.assignment.list.list_command import (
    ListAssignmentsCommand,
)
from src.application.capacitation.assignment.list.list_usecase import (
    ListAssignmentsUseCase,
)
from src.application.errors import SubsidiaryNotFoundError
from src.domain.errors import AccessDeniedError
from src.domain.models.employee import RecordMetadata
from src.domain.models.employee_capacitation import EmployeeCapacitation
from src.domain.models.role_name import RoleName
from tests.fakes import (
    NOW,
    FakeCapacitationRepository,
    FakeClock,
    FakeEmployeeCapacitationRepository,
    FakeSubsidiaryRepository,
    make_capacitation,
    make_employee,
    make_principal,
)


def assignment(id, employee_id, capacitation_id=3, **overrides):
    metadata = RecordMetadata(
        created_by=10, lastly_updated_by=10, created_at=NOW, lastly_updated_at=NOW
    )
    return EmployeeCapacitation(
        employee_id=employee_id,
        capacitation_id=capacitation_id,
        metadata=metadata,
        id=id,
        **overrides,
    )


@pytest.fixture
def usecase():
    employees = [
        make_employee(id=11, name="Bob", email="b@example.com"),
        make_employee(id=12, name="Eve", email="e@example.com", subsidiary_id=2),
    ]
    courses = [
        make_capacitation(id=3, due_at=date(2024, 12, 1)),
        make_capacitation(id=4, due_at=date(2026, 1, 1)),
    ]
    assignments = FakeEmployeeCapacitationRepository(
        assignment(1, 11, 3),  # pending and overdue (course deadline passed)
        assignment(2, 11, 4),  # pending, not overdue
        assignment(3, 11, 3, is_pending=False, accredited_at=NOW),
        assignment(4, 12, 3),  # other site
        employees=employees,
        capacitations=courses,
    )
    return ListAssignmentsUseCase(
        assignments, FakeSubsidiaryRepository(), FakeClock()
    )


def ids(result):
    return [v.assignment.id for v in result.items]


def run(usecase, role=RoleName.MANAGER, **filters):
    return usecase.execute(
        ListAssignmentsCommand(principal=make_principal(role), **filters)
    )


@pytest.mark.parametrize("role", [RoleName.COORDINATOR, RoleName.MANAGER])
def test_local_caller_sees_only_own_site(usecase, role):
    result = run(usecase, role)
    assert ids(result) == [1, 2, 3]
    assert result.total == 3


def test_director_sees_every_site_and_may_narrow(usecase):
    assert ids(run(usecase, RoleName.DIRECTOR)) == [1, 2, 3, 4]
    assert ids(run(usecase, RoleName.DIRECTOR, subsidiary_id=2)) == [4]


def test_view_carries_employee_course_and_overdue(usecase):
    view = run(usecase).items[0]
    assert view.employee_name == "Bob"
    assert view.capacitation_name == "Fire safety"
    assert view.course_due_at == date(2024, 12, 1)
    assert view.overdue is True


def test_filters_by_overdue_pending_course_and_employee(usecase):
    assert ids(run(usecase, overdue=True)) == [1]
    assert ids(run(usecase, overdue=False)) == [2, 3]
    assert ids(run(usecase, is_pending=False)) == [3]
    assert ids(run(usecase, capacitation_id=4)) == [2]
    assert ids(run(usecase, employee_id=11)) == [1, 2, 3]


def test_paging_keeps_total(usecase):
    result = run(usecase, limit=1, offset=1)
    assert ids(result) == [2]
    assert result.total == 3


def test_local_caller_cannot_name_another_site(usecase):
    with pytest.raises(AccessDeniedError):
        run(usecase, subsidiary_id=2)


def test_employee_role_is_denied(usecase):
    with pytest.raises(AccessDeniedError):
        run(usecase, RoleName.EMPLOYEE)


def test_unknown_site_is_not_found(usecase):
    with pytest.raises(SubsidiaryNotFoundError):
        run(usecase, RoleName.DIRECTOR, subsidiary_id=99)
