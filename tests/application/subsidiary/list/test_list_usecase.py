import pytest

from src.application.errors import InvalidCommandError
from src.application.subsidiary.list.list_command import ListSubsidiariesCommand
from src.application.subsidiary.list.list_usecase import ListSubsidiariesUseCase
from src.domain.errors import AccessDeniedError
from src.domain.models.role_name import RoleName
from tests.fakes import FakeSubsidiaryRepository, make_principal


def run(role, subsidiaries=None):
    usecase = ListSubsidiariesUseCase(subsidiaries or FakeSubsidiaryRepository())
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
