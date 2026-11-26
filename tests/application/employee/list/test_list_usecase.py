import pytest
from src.application.employee.list.list_command import ListEmployeesCommand
from src.application.employee.list.list_usecase import ListEmployeesUseCase
from src.application.errors import SubsidiaryNotFoundError
from src.domain.errors import AccessDeniedError
from src.domain.models.role_name import RoleName
from tests.fakes import (
    FakeEmployeeRepository,
    FakeSubsidiaryRepository,
    make_employee,
    make_principal,
)


@pytest.fixture
def usecase():
    employees = FakeEmployeeRepository(
        make_employee(id=10, email="a@x.com", subsidiary_id=1, room_id=1),
        make_employee(id=11, email="b@x.com", subsidiary_id=1),
        make_employee(id=12, email="c@x.com", subsidiary_id=2),
    )
    return ListEmployeesUseCase(employees, FakeSubsidiaryRepository())


def ids(result):
    return [v.employee.id for v in result.items]


@pytest.mark.parametrize("role", [RoleName.MANAGER, RoleName.COORDINATOR])
def test_local_caller_gets_own_site_by_default(usecase, role):
    result = usecase.execute(ListEmployeesCommand(principal=make_principal(role)))
    assert ids(result) == [10, 11]
    assert result.total == 2


def test_local_caller_may_name_own_site(usecase):
    command = ListEmployeesCommand(
        principal=make_principal(RoleName.MANAGER), subsidiary_id=1
    )
    assert ids(usecase.execute(command)) == [10, 11]


@pytest.mark.parametrize("role", [RoleName.MANAGER, RoleName.COORDINATOR])
def test_local_caller_cannot_list_another_site(usecase, role):
    command = ListEmployeesCommand(principal=make_principal(role), subsidiary_id=2)
    with pytest.raises(AccessDeniedError):
        usecase.execute(command)


def test_director_gets_all_sites_or_the_requested_one(usecase):
    director = make_principal(RoleName.DIRECTOR)
    assert ids(usecase.execute(ListEmployeesCommand(principal=director))) == [10, 11, 12]
    assert ids(
        usecase.execute(ListEmployeesCommand(principal=director, subsidiary_id=2))
    ) == [12]


def test_director_unknown_site_is_not_found(usecase):
    command = ListEmployeesCommand(
        principal=make_principal(RoleName.DIRECTOR), subsidiary_id=99
    )
    with pytest.raises(SubsidiaryNotFoundError):
        usecase.execute(command)


def test_employee_role_is_denied(usecase):
    with pytest.raises(AccessDeniedError):
        usecase.execute(ListEmployeesCommand(principal=make_principal(RoleName.EMPLOYEE)))


def test_filters_and_paging(usecase):
    manager = make_principal(RoleName.MANAGER)
    assert ids(usecase.execute(ListEmployeesCommand(principal=manager, room_id=1))) == [10]
    page = usecase.execute(ListEmployeesCommand(principal=manager, limit=1, offset=1))
    assert ids(page) == [11]
    assert page.total == 2
