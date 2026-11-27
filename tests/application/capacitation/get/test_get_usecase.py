import pytest

from src.application.capacitation.get.get_command import GetCapacitationCommand
from src.application.capacitation.get.get_usecase import GetCapacitationUseCase
from src.application.errors import CapacitationNotFoundError
from src.domain.errors import AccessDeniedError
from src.domain.models.role_name import RoleName
from tests.fakes import (
    FakeCapacitationRepository,
    FakeEmployeeRepository,
    make_capacitation,
    make_employee,
    make_principal,
)


@pytest.fixture
def usecase():
    return GetCapacitationUseCase(
        FakeCapacitationRepository(
            make_capacitation(id=1, subsidiary_id=1),
            make_capacitation(id=2, subsidiary_id=2),
            make_capacitation(id=3, subsidiary_id=0),
        ),
        FakeEmployeeRepository(make_employee(id=10, name="Ana")),
    )


def get(usecase, role, capacitation_id):
    return usecase.execute(
        GetCapacitationCommand(
            principal=make_principal(role), capacitation_id=capacitation_id
        )
    )


@pytest.mark.parametrize("role", [RoleName.MANAGER, RoleName.COORDINATOR])
@pytest.mark.parametrize("course_id", [1, 3])
def test_local_caller_reads_own_site_and_foundation_wide(usecase, role, course_id):
    assert get(usecase, role, course_id).capacitation.id == course_id


@pytest.mark.parametrize("role", [RoleName.MANAGER, RoleName.COORDINATOR])
def test_local_caller_denied_for_another_site(usecase, role):
    with pytest.raises(AccessDeniedError):
        get(usecase, role, 2)


def test_director_reads_any_course_with_creator_name(usecase):
    view = get(usecase, RoleName.DIRECTOR, 2)
    assert view.capacitation.id == 2
    assert view.created_by_name == "Ana"


def test_unknown_creator_gives_none_name():
    usecase = GetCapacitationUseCase(
        FakeCapacitationRepository(make_capacitation(id=1)), FakeEmployeeRepository()
    )
    assert get(usecase, RoleName.MANAGER, 1).created_by_name is None


def test_employee_role_denied_even_for_missing_id(usecase):
    with pytest.raises(AccessDeniedError):
        get(usecase, RoleName.EMPLOYEE, 999)


def test_missing_course_is_not_found(usecase):
    with pytest.raises(CapacitationNotFoundError):
        get(usecase, RoleName.MANAGER, 999)
