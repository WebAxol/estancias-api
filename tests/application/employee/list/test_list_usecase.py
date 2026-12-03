import pytest
from src.application.employee.list.list_command import ListEmployeesCommand
from src.application.employee.list.list_usecase import ListEmployeesUseCase
from src.application.errors import SubsidiaryNotFoundError
from src.domain.errors import AccessDeniedError
from src.domain.models.role_name import RoleName
from tests.fakes import (
    FakeDeniedPermissionRepository,
    FakeEmployeeRepository,
    FakeRoleRepository,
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
    return ListEmployeesUseCase(
        employees,
        FakeSubsidiaryRepository(),
        FakeRoleRepository(),
        FakeDeniedPermissionRepository(),
    )


def ids(result):
    return [v.employee.id for v in result.page.items]


@pytest.mark.parametrize("role", [RoleName.MANAGER, RoleName.COORDINATOR])
def test_local_caller_gets_own_site_by_default(usecase, role):
    result = usecase.execute(ListEmployeesCommand(principal=make_principal(role)))
    assert ids(result) == [10, 11]
    assert result.page.total == 2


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
    assert page.page.total == 2


def _manager_with_permission_read():
    return make_principal(
        RoleName.MANAGER,
        permissions=set(FakeRoleRepository().permissions_for(3))
        | {"read.employee_permission"},
    )


def test_with_permissions_false_has_no_permissions_entries(usecase):
    manager = make_principal(RoleName.MANAGER)
    result = usecase.execute(ListEmployeesCommand(principal=manager))
    assert result.permissions == {}


def test_with_permissions_true_requires_read_employee_permission(usecase):
    manager = make_principal(RoleName.MANAGER)
    denied = FakeDeniedPermissionRepository()
    use_case = ListEmployeesUseCase(
        usecase._employees, FakeSubsidiaryRepository(), FakeRoleRepository(), denied
    )
    with pytest.raises(AccessDeniedError):
        use_case.execute(ListEmployeesCommand(principal=manager, with_permissions=True))
    assert denied.denied_for_many_calls == []


def test_with_permissions_builds_map_for_coordinators_only():
    employees = FakeEmployeeRepository(
        make_employee(id=10, email="a@x.com", subsidiary_id=1, role_id=2),
        make_employee(id=11, email="b@x.com", subsidiary_id=1, role_id=3),
    )
    denied = FakeDeniedPermissionRepository(
        {10: {"write.incident.local"}}
    )
    roles = FakeRoleRepository()
    use_case = ListEmployeesUseCase(
        employees, FakeSubsidiaryRepository(), roles, denied
    )
    manager = _manager_with_permission_read()
    result = use_case.execute(
        ListEmployeesCommand(principal=manager, with_permissions=True)
    )
    coordinator_map = result.permissions[10]
    assert coordinator_map is not None
    assert coordinator_map["write.incident.local"] is False
    assert all(
        v is True for k, v in coordinator_map.items() if k != "write.incident.local"
    )
    assert result.permissions[11] is None
    assert denied.denied_for_many_calls == [[10]]


def test_with_permissions_true_without_read_employee_permission_is_denied(usecase):
    """Requirement 4.3: no read.employee_permission means no access and no
    Denied_Set query, even though the caller otherwise has read.employee.*."""
    manager = make_principal(RoleName.MANAGER)
    denied = FakeDeniedPermissionRepository()
    use_case = ListEmployeesUseCase(
        usecase._employees, FakeSubsidiaryRepository(), FakeRoleRepository(), denied
    )
    with pytest.raises(AccessDeniedError):
        use_case.execute(ListEmployeesCommand(principal=manager, with_permissions=True))
    assert denied.denied_for_many_calls == []


def test_with_permissions_true_with_only_the_additional_permission_is_denied(usecase):
    """Requirement 4.4: holding read.employee_permission alone, without any
    read.employee.local/.global scope permission, is still access denied."""
    principal = make_principal(
        RoleName.EMPLOYEE, permissions={"read.employee_permission"}
    )
    denied = FakeDeniedPermissionRepository()
    use_case = ListEmployeesUseCase(
        usecase._employees, FakeSubsidiaryRepository(), FakeRoleRepository(), denied
    )
    with pytest.raises(AccessDeniedError):
        use_case.execute(ListEmployeesCommand(principal=principal, with_permissions=True))
    assert denied.denied_for_many_calls == []


def test_with_permissions_local_caller_only_sees_own_site_coordinators():
    """Requirement 4.6: a local caller's Denied_Set/permission map is limited
    to the Coordinators visible under their own-site scope."""
    employees = FakeEmployeeRepository(
        make_employee(id=10, email="a@x.com", subsidiary_id=1, role_id=2),
        make_employee(id=12, email="c@x.com", subsidiary_id=2, role_id=2),
    )
    denied = FakeDeniedPermissionRepository()
    use_case = ListEmployeesUseCase(
        employees, FakeSubsidiaryRepository(), FakeRoleRepository(), denied
    )
    manager = _manager_with_permission_read()
    result = use_case.execute(
        ListEmployeesCommand(principal=manager, with_permissions=True)
    )
    assert ids(result) == [10]
    assert set(result.permissions) == {10}
    assert result.permissions[10] is not None
    assert denied.denied_for_many_calls == [[10]]


def test_with_permissions_global_caller_sees_coordinators_across_sites():
    """Requirement 4.7: a global caller's permission map covers Coordinators
    from every site in the page."""
    employees = FakeEmployeeRepository(
        make_employee(id=10, email="a@x.com", subsidiary_id=1, role_id=2),
        make_employee(id=12, email="c@x.com", subsidiary_id=2, role_id=2),
    )
    denied = FakeDeniedPermissionRepository()
    use_case = ListEmployeesUseCase(
        employees, FakeSubsidiaryRepository(), FakeRoleRepository(), denied
    )
    director = make_principal(
        RoleName.DIRECTOR,
        permissions=set(FakeRoleRepository().permissions_for(4))
        | {"read.employee_permission"},
    )
    result = use_case.execute(
        ListEmployeesCommand(principal=director, with_permissions=True)
    )
    assert ids(result) == [10, 12]
    assert set(result.permissions) == {10, 12}
    assert result.permissions[10] is not None
    assert result.permissions[12] is not None
    assert denied.denied_for_many_calls == [[10, 12]]
