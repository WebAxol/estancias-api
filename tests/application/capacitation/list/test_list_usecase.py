import pytest

from src.application.capacitation.list.list_command import ListCapacitationsCommand
from src.application.capacitation.list.list_usecase import ListCapacitationsUseCase
from src.application.errors import SubsidiaryNotFoundError
from src.domain.errors import AccessDeniedError
from src.domain.models.role_name import RoleName
from tests.fakes import (
    FakeCapacitationRepository,
    FakeSubsidiaryRepository,
    make_capacitation,
    make_principal,
)


@pytest.fixture
def usecase():
    return ListCapacitationsUseCase(
        FakeCapacitationRepository(
            make_capacitation(id=1, subsidiary_id=1),
            make_capacitation(id=2, subsidiary_id=2),
            make_capacitation(id=3, subsidiary_id=0),
            creator_names={10: "Ana"},
        ),
        FakeSubsidiaryRepository(),
    )


def ids(usecase, role, **fields):
    result = usecase.execute(
        ListCapacitationsCommand(principal=make_principal(role), **fields)
    )
    return [v.capacitation.id for v in result]


@pytest.mark.parametrize("role", [RoleName.MANAGER, RoleName.COORDINATOR])
def test_local_caller_sees_own_site_and_foundation_wide(usecase, role):
    assert ids(usecase, role) == [1, 3]


@pytest.mark.parametrize("role", [RoleName.MANAGER, RoleName.COORDINATOR])
def test_local_caller_denied_for_another_site(usecase, role):
    with pytest.raises(AccessDeniedError):
        ids(usecase, role, subsidiary_id=2)


def test_director_sees_every_site_with_creator_name(usecase):
    result = usecase.execute(
        ListCapacitationsCommand(principal=make_principal(RoleName.DIRECTOR))
    )
    assert [v.capacitation.id for v in result] == [1, 2, 3]
    assert result[0].created_by_name == "Ana"


def test_director_narrows_by_site(usecase):
    assert ids(usecase, RoleName.DIRECTOR, subsidiary_id=2) == [2]
    assert ids(usecase, RoleName.DIRECTOR, subsidiary_id=0) == [3]


def test_unknown_site_is_not_found(usecase):
    with pytest.raises(SubsidiaryNotFoundError):
        ids(usecase, RoleName.DIRECTOR, subsidiary_id=99)


def test_employee_role_is_denied(usecase):
    with pytest.raises(AccessDeniedError):
        ids(usecase, RoleName.EMPLOYEE)
