import pytest
from src.application.errors import InvalidCommandError, SubsidiaryNotFoundError
from src.application.subsidiary.get.get_command import GetSubsidiaryCommand
from src.application.subsidiary.get.get_usecase import GetSubsidiaryUseCase
from src.domain.errors import AccessDeniedError
from src.domain.models.role_name import RoleName
from tests.fakes import FakeSubsidiaryRepository, make_principal


def run(principal, subsidiaries=None):
    usecase = GetSubsidiaryUseCase(subsidiaries or FakeSubsidiaryRepository())
    return usecase.execute(GetSubsidiaryCommand(principal))


@pytest.mark.parametrize("role", [RoleName.MANAGER, RoleName.COORDINATOR])
def test_local_caller_gets_own_site(role):
    assert run(make_principal(role)).id == 1


def test_caller_gets_the_site_of_their_principal():
    assert run(make_principal(RoleName.MANAGER, subsidiary_id=2)).id == 2


def test_director_without_site_is_not_found():
    with pytest.raises(SubsidiaryNotFoundError):
        run(make_principal(RoleName.DIRECTOR))


def test_director_with_a_site_gets_it():
    assert run(make_principal(RoleName.DIRECTOR, subsidiary_id=2)).id == 2


def test_missing_site_is_not_found():
    with pytest.raises(SubsidiaryNotFoundError):
        run(make_principal(RoleName.MANAGER, subsidiary_id=9))


def test_site_zero_is_not_found():
    repo = FakeSubsidiaryRepository(subsidiaries=(0, 1))
    with pytest.raises(SubsidiaryNotFoundError):
        run(make_principal(RoleName.MANAGER, subsidiary_id=0), repo)


def test_employee_role_is_denied():
    with pytest.raises(AccessDeniedError):
        run(make_principal(RoleName.EMPLOYEE))


def test_command_requires_principal():
    with pytest.raises(InvalidCommandError, match="principal"):
        GetSubsidiaryCommand(principal=None)
