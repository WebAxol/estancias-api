import pytest

from src.application.capacitation.me.complete.complete_command import (
    CompleteMyAssignmentCommand,
)
from src.application.capacitation.me.complete.complete_usecase import (
    CompleteMyAssignmentUseCase,
)
from src.application.capacitation.me.get.get_command import GetMyAssignmentCommand
from src.application.capacitation.me.get.get_usecase import GetMyAssignmentUseCase
from src.application.capacitation.me.list.list_command import ListMyAssignmentsCommand
from src.application.capacitation.me.list.list_usecase import ListMyAssignmentsUseCase
from src.application.errors import (
    AssignmentNotFoundError,
    AssignmentNotPendingError,
    InvalidCommandError,
)
from src.domain.models.role_name import RoleName
from tests.application.capacitation.assign.test_assign_usecase import make_assignment
from tests.fakes import (
    NOW,
    FakeClock,
    FakeEmployeeCapacitationRepository,
    make_capacitation,
    make_employee,
    make_principal,
)

ME = make_principal(RoleName.EMPLOYEE, employee_id=10)


@pytest.fixture
def repo():
    return FakeEmployeeCapacitationRepository(
        make_assignment(id=1, employee_id=10),
        make_assignment(id=2, employee_id=10, is_pending=False, accredited_at=NOW),
        make_assignment(id=3, employee_id=11),
        employees=[make_employee(id=10), make_employee(id=11, email="b@example.com")],
        capacitations=[make_capacitation(id=3)],
    )


@pytest.mark.parametrize("role", list(RoleName))
def test_every_role_lists_only_own_pending_by_default(repo, role):
    me = make_principal(role, employee_id=10)
    views = ListMyAssignmentsUseCase(repo, FakeClock()).execute(
        ListMyAssignmentsCommand(principal=me)
    )
    assert [v.assignment.id for v in views] == [1]


def test_list_all_when_pending_is_false(repo):
    views = ListMyAssignmentsUseCase(repo, FakeClock()).execute(
        ListMyAssignmentsCommand(principal=ME, pending=False)
    )
    assert [v.assignment.id for v in views] == [1, 2]


def test_get_own_assignment(repo):
    view = GetMyAssignmentUseCase(repo, FakeClock()).execute(
        GetMyAssignmentCommand(principal=ME, assignment_id=2)
    )
    assert view.assignment.id == 2 and view.capacitation_name == "Fire safety"


@pytest.mark.parametrize("assignment_id", [3, 99])
def test_get_other_or_missing_assignment_is_not_found(repo, assignment_id):
    with pytest.raises(AssignmentNotFoundError):
        GetMyAssignmentUseCase(repo, FakeClock()).execute(
            GetMyAssignmentCommand(principal=ME, assignment_id=assignment_id)
        )


def test_complete_sets_accredited_at_to_server_time(repo):
    view = CompleteMyAssignmentUseCase(repo, FakeClock()).execute(
        CompleteMyAssignmentCommand(principal=ME, assignment_id=1)
    )
    assert view.assignment.is_pending is False
    assert view.assignment.accredited_at == NOW


def test_complete_twice_is_a_conflict(repo):
    with pytest.raises(AssignmentNotPendingError):
        CompleteMyAssignmentUseCase(repo, FakeClock()).execute(
            CompleteMyAssignmentCommand(principal=ME, assignment_id=2)
        )


@pytest.mark.parametrize("assignment_id", [3, 99])
def test_complete_other_or_missing_is_not_found_and_changes_nothing(repo, assignment_id):
    with pytest.raises(AssignmentNotFoundError):
        CompleteMyAssignmentUseCase(repo, FakeClock()).execute(
            CompleteMyAssignmentCommand(principal=ME, assignment_id=assignment_id)
        )
    assert repo.find_by_id(3).is_pending


def test_commands_validate_input():
    with pytest.raises(InvalidCommandError):
        ListMyAssignmentsCommand(principal=ME, pending="yes")
    for command in (GetMyAssignmentCommand, CompleteMyAssignmentCommand):
        with pytest.raises(InvalidCommandError):
            command(principal=ME, assignment_id=0)
        with pytest.raises(InvalidCommandError):
            command(principal=None, assignment_id=1)
