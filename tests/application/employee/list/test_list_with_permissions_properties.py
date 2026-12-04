"""Properties 3 and 4 of the coordinator-permission-overrides design, as
exercised through `ListEmployeesUseCase`.

Property 3 validates that turning `withPermissions` on never changes which
employees are returned, only whether a `permissions` field is attached.
Property 4 validates that the page's Denied_Sets are loaded with exactly one
query regardless of page size or how many Coordinators it contains.
"""

from hypothesis import given, strategies as st

from src.application.employee.list.list_command import ListEmployeesCommand
from src.application.employee.list.list_usecase import ListEmployeesUseCase
from src.domain.models.role_name import RoleName
from tests.fakes import (
    DEFAULT_OVERRIDABLE_PERMISSIONS,
    DEFAULT_PERMISSIONS,
    ROLE_IDS,
    FakeDeniedPermissionRepository,
    FakeEmployeeRepository,
    FakeRoleRepository,
    FakeSubsidiaryRepository,
    make_employee,
    make_principal,
)

_LISTED_ROLES = [RoleName.EMPLOYEE, RoleName.COORDINATOR, RoleName.MANAGER, RoleName.DIRECTOR]
_CALLER_ROLES = [RoleName.MANAGER, RoleName.DIRECTOR]

employee_specs = st.lists(
    st.tuples(st.sampled_from(_LISTED_ROLES), st.sampled_from([1, 2])),
    min_size=0,
    max_size=8,
)
caller_roles = st.sampled_from(_CALLER_ROLES)
pages = st.tuples(st.integers(min_value=1, max_value=10), st.integers(min_value=0, max_value=10))


def _build(specs, caller_role, denied_by_coordinator_index):
    """Builds the employee repository, the `read.employee_permission`-holding
    caller and the Denied_Set repository for a given set of (role, subsidiary)
    employee specs."""
    employees = [
        make_employee(
            id=100 + i,
            email=f"e{i}@x.com",
            subsidiary_id=subsidiary_id,
            role_id=ROLE_IDS[role],
        )
        for i, (role, subsidiary_id) in enumerate(specs)
    ]
    employee_repo = FakeEmployeeRepository(*employees)
    coordinator_role_permissions = sorted(DEFAULT_PERMISSIONS[RoleName.COORDINATOR])
    denied: dict[int, frozenset[str]] = {}
    for index, names in denied_by_coordinator_index.items():
        if index < len(employees):
            denied[employees[index].id] = frozenset(names)
    denied_repo = FakeDeniedPermissionRepository(denied)
    caller = make_principal(
        caller_role,
        permissions=set(DEFAULT_PERMISSIONS[caller_role]) | {"read.employee_permission"},
    )
    usecase = ListEmployeesUseCase(
        employee_repo, FakeSubsidiaryRepository(), FakeRoleRepository(), denied_repo
    )
    return usecase, caller, employees


@given(
    employee_specs,
    caller_roles,
    pages,
    st.data(),
)
def test_with_permissions_never_changes_the_returned_employees(
    specs, caller_role, page, data
):
    """For every filter, page and caller that produces a successful listing,
    the ordered sequence of employee ids is identical whether
    `with_permissions` is true or false; the only difference is the
    `permissions` field, which is always null for a non-Coordinator entry and
    always a Permission_Map for a Coordinator entry."""
    limit, offset = page
    coordinator_role_permissions = sorted(DEFAULT_PERMISSIONS[RoleName.COORDINATOR])
    coordinator_indexes = [
        i for i, (role, _) in enumerate(specs) if role is RoleName.COORDINATOR
    ]
    denied_by_coordinator_index = {
        i: data.draw(st.sets(st.sampled_from(coordinator_role_permissions)))
        if coordinator_role_permissions
        else set()
        for i in coordinator_indexes
    }

    usecase, caller, employees = _build(specs, caller_role, denied_by_coordinator_index)

    command_without = ListEmployeesCommand(
        principal=caller, limit=limit, offset=offset, with_permissions=False
    )
    command_with = ListEmployeesCommand(
        principal=caller, limit=limit, offset=offset, with_permissions=True
    )

    result_without = usecase.execute(command_without)
    result_with = usecase.execute(command_with)

    ids_without = [view.employee.id for view in result_without.page.items]
    ids_with = [view.employee.id for view in result_with.page.items]

    # The listed employees and their order never depend on with_permissions.
    assert ids_without == ids_with
    assert result_without.page.total == result_with.page.total

    # Without the flag, no permissions entries are attached at all.
    assert result_without.permissions == {}

    # A Manager caller only sees the Overridable subset of the Coordinator
    # baseline; every other caller role still sees the full baseline.
    expected_keys = (
        set(coordinator_role_permissions)
        & DEFAULT_OVERRIDABLE_PERMISSIONS[RoleName.COORDINATOR]
        if caller_role is RoleName.MANAGER
        else set(coordinator_role_permissions)
    )

    for view in result_with.page.items:
        value = result_with.permissions[view.employee.id]
        if view.role_name is RoleName.COORDINATOR:
            assert value is not None
            assert set(value.keys()) == expected_keys
            denied = {
                employees[i].id: frozenset(names)
                for i, names in denied_by_coordinator_index.items()
            }.get(view.employee.id, frozenset())
            for permission, active in value.items():
                assert active == (permission not in denied)
        else:
            assert value is None


@given(
    employee_specs,
    caller_roles,
    pages,
)
def test_with_permissions_loads_denied_sets_with_exactly_one_query(
    specs, caller_role, page
):
    """**Property 4: Denied sets for a page are loaded with exactly one query**

    **Validates: Requirement 4.14**

    Whenever `with_permissions` is true and the resulting page contains at
    least one Coordinator, `denied_for_many` is called exactly once per
    `execute()` call, regardless of the page size or how many Coordinators it
    contains. When the page contains no Coordinator, it is not called at all.
    """
    limit, offset = page
    usecase, caller, employees = _build(specs, caller_role, {})

    command = ListEmployeesCommand(
        principal=caller, limit=limit, offset=offset, with_permissions=True
    )
    result = usecase.execute(command)

    denied_repo = usecase._denied_permissions
    has_coordinator_in_page = any(
        view.role_name is RoleName.COORDINATOR for view in result.page.items
    )

    if has_coordinator_in_page:
        assert len(denied_repo.denied_for_many_calls) == 1
    else:
        assert len(denied_repo.denied_for_many_calls) == 0
