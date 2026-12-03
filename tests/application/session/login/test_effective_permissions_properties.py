"""Property 1 of the coordinator-permission-overrides design, as exercised
through `LoginUseCase`: effective permissions agree with Role_Permissions
minus the Denied_Set.

**Validates: Requirements 3.1, 3.2, 3.3, 3.4, 4.10, 4.11, 4.12, 5.5, 9.1, 9.3**
"""

from hypothesis import given, strategies as st

from src.application.session.login.login_command import LoginCommand
from src.application.session.login.login_usecase import LoginUseCase
from src.domain.models.role_name import RoleName
from tests.fakes import (
    DEFAULT_PERMISSIONS,
    ROLE_IDS,
    FakeClock,
    FakeDeniedPermissionRepository,
    FakeEmployeeRepository,
    FakeLoginAttemptRepository,
    FakePasswordHasher,
    FakeRoleRepository,
    FakeSubsidiaryRepository,
    FakeTokenIssuer,
    make_employee,
)

roles = st.sampled_from(list(RoleName))


def _login(role: RoleName, denied: frozenset[str]):
    employee = make_employee(role_id=ROLE_IDS[role], subsidiary_id=1)
    employees = FakeEmployeeRepository(employee)
    usecase = LoginUseCase(
        employees,
        FakeRoleRepository(),
        FakeLoginAttemptRepository(),
        FakePasswordHasher(),
        FakeTokenIssuer(),
        FakeClock(),
        FakeSubsidiaryRepository(),
        FakeDeniedPermissionRepository({employee.id: denied}),
    )
    return usecase.execute(LoginCommand("ana@example.com", "secret"))


@given(roles, st.data())
def test_effective_permissions_equal_role_permissions_minus_denied(role, data):
    """For every role's `Role_Permissions` and every subset of it taken as the
    `Denied_Set`, the token claims' and the profile's effective permissions
    are exactly `Role_Permissions - Denied_Set`: a subset of the role's
    permissions, agreeing membership-by-membership with `Denied_Set`, for
    both the empty set and the full set of denies."""
    role_permissions = DEFAULT_PERMISSIONS[role]
    denied = frozenset(
        data.draw(st.sets(st.sampled_from(sorted(role_permissions))))
        if role_permissions
        else set()
    )

    result = _login(role, denied)

    expected = role_permissions - denied
    assert result.issued.session.permissions == expected
    assert result.profile.permissions == expected
    # Effective permissions never exceed the role's own permission set.
    assert result.profile.permissions <= role_permissions
    # Membership agrees with the Denied_Set for every permission of the role.
    for permission in role_permissions:
        assert (permission in result.profile.permissions) == (permission not in denied)
    for permission in denied:
        assert permission not in result.profile.permissions


@given(roles, st.sets(st.text(min_size=1, max_size=20)))
def test_denies_outside_role_permissions_never_change_the_outcome(role, extra_denied):
    """A `Denied_Set` entry naming a permission the role never had has no
    effect: the effective permissions still equal the role's full
    `Role_Permissions` and never contain anything outside it."""
    role_permissions = DEFAULT_PERMISSIONS[role]
    denied = frozenset(extra_denied) - role_permissions

    result = _login(role, denied)

    assert result.profile.permissions == role_permissions
    assert result.profile.permissions <= role_permissions
