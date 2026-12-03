import pytest

from src.application.errors import InvalidCommandError
from src.application.subsidiary.list.list_command import ListSubsidiariesCommand
from src.application.subsidiary.list.list_usecase import ListSubsidiariesUseCase
from src.domain.errors import AccessDeniedError
from src.domain.models.role_name import RoleName
from src.domain.models.manager_summary import ManagerSummary
from tests.fakes import FakeManagerQuery, FakeSubsidiaryRepository, make_principal


def run(role, subsidiaries=None, managers=None):
    usecase = ListSubsidiariesUseCase(
        subsidiaries or FakeSubsidiaryRepository(), managers or FakeManagerQuery()
    )
    return usecase.execute(ListSubsidiariesCommand(make_principal(role)))


@pytest.mark.parametrize("role", [RoleName.MANAGER, RoleName.COORDINATOR])
def test_local_caller_sees_own_site(role):
    assert [s.id for s in run(role)] == [1]


def test_director_sees_all_sites_without_null_site():
    repo = FakeSubsidiaryRepository(subsidiaries=(0, 1, 2))
    assert [s.id for s in run(RoleName.DIRECTOR, repo)] == [1, 2]


def test_employee_role_is_denied():
    with pytest.raises(AccessDeniedError):
        run(RoleName.EMPLOYEE)


def test_command_requires_principal():
    with pytest.raises(InvalidCommandError, match="principal"):
        ListSubsidiariesCommand(principal=None)


def test_managers_attached_or_none_with_single_lookup():
    ana = ManagerSummary(7, "Ana", "ana@example.com")
    managers = FakeManagerQuery({1: ana})
    repo = FakeSubsidiaryRepository(subsidiaries=(1, 2))
    result = run(RoleName.DIRECTOR, repo, managers)
    assert [s.manager for s in result] == [ana, None]
    assert managers.calls == 1 and managers.received == [[1, 2]]


def test_empty_result_returns_empty_list():
    repo = FakeSubsidiaryRepository(subsidiaries=())
    assert run(RoleName.DIRECTOR, repo) == []
