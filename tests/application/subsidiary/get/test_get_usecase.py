import pytest
from src.application.errors import InvalidCommandError, SubsidiaryNotFoundError
from src.application.subsidiary.get.get_command import GetSubsidiaryCommand
from src.application.subsidiary.get.get_usecase import GetSubsidiaryUseCase
from src.domain.models.role_name import RoleName
from src.domain.models.manager_summary import ManagerSummary
from tests.fakes import FakeManagerQuery, FakeSubsidiaryRepository, make_principal


def run(principal, subsidiaries=None, managers=None):
    usecase = GetSubsidiaryUseCase(
        subsidiaries or FakeSubsidiaryRepository(), managers or FakeManagerQuery()
    )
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


def test_employee_role_gets_own_site():
    assert run(make_principal(RoleName.EMPLOYEE)).id == 1


def test_command_requires_principal():
    with pytest.raises(InvalidCommandError, match="principal"):
        GetSubsidiaryCommand(principal=None)


def test_manager_attached_with_single_lookup():
    ana = ManagerSummary(7, "Ana", "ana@example.com")
    managers = FakeManagerQuery({1: ana})
    assert run(make_principal(RoleName.MANAGER), managers=managers).manager == ana
    assert managers.calls == 1 and managers.received == [[1]]


def test_missing_manager_is_none():
    assert run(make_principal(RoleName.MANAGER)).manager is None


def test_not_found_never_queries_managers():
    managers = FakeManagerQuery()
    with pytest.raises(SubsidiaryNotFoundError):
        run(make_principal(RoleName.DIRECTOR), managers=managers)
    with pytest.raises(SubsidiaryNotFoundError):
        run(make_principal(RoleName.MANAGER, subsidiary_id=99), managers=managers)
    assert managers.calls == 0
