"""Properties 1 to 3 of the access policy (design: Correctness Properties)."""

from hypothesis import given, strategies as st

from src.domain.errors import AccessDeniedError
from src.domain.models.role_name import RoleName
from src.domain.policies import access_policy as policy
from tests.fakes import make_principal

DOMAINS = ["employee", "attendance", "capacitation"]
site = st.one_of(st.none(), st.integers(min_value=0, max_value=5))
own_site = st.one_of(st.none(), st.integers(min_value=0, max_value=5))
room = st.one_of(st.none(), st.integers(min_value=1, max_value=5))
roles = st.sampled_from(list(RoleName))
domains = st.sampled_from(DOMAINS)


def _outcome(principal, domain, requested):
    try:
        return policy.resolve_scope(principal, domain, requested)
    except AccessDeniedError:
        return None


@given(roles, domains, own_site, site, st.booleans())
def test_scope_is_total_and_safe(role, domain, own, requested, with_global):
    """**Validates: Requirements 1.3, 1.5**"""
    permissions = [f"read.{domain}.local"]
    if with_global:
        permissions.append(f"read.{domain}.global")
    principal = make_principal(role, permissions, subsidiary_id=own)
    scope = _outcome(principal, domain, requested)
    if not with_global and scope is not None:
        assert scope.subsidiary_id == own


@given(roles, domains, own_site, site)
def test_local_only_never_leaves_own_site(role, domain, own, requested):
    """**Validates: Requirements 1.3, 1.5**"""
    principal = make_principal(role, [f"read.{domain}.local"], subsidiary_id=own)
    scope = _outcome(principal, domain, requested)
    if scope is not None:
        assert scope.subsidiary_id == own
    if requested is not None and requested != own:
        assert scope is None


@given(roles, domains, own_site, site, st.sets(st.sampled_from(["x.y", "read.employee.local", "read.attendance.local", "read.capacitation.local"])))
def test_global_dominates(role, domain, own, requested, extra):
    """**Validates: Requirements 1.2**"""
    base = make_principal(role, extra, subsidiary_id=own)
    upgraded = make_principal(
        role, set(extra) | {f"read.{domain}.global"}, subsidiary_id=own
    )
    if _outcome(base, domain, requested) is not None:
        assert _outcome(upgraded, domain, requested) is not None


@given(own_site, site, room, room, st.booleans())
def test_coordinator_room_confinement(own, req_site, own_room, req_room, with_global):
    """**Validates: Requirements 8.5, 9.1**"""
    permissions = ["read.attendance.local"]
    if with_global:
        permissions.append("read.attendance.global")
    principal = make_principal(
        RoleName.COORDINATOR, permissions, subsidiary_id=own, room_id=own_room
    )
    try:
        scope = policy.attendance_scope(principal, req_site, req_room)
    except AccessDeniedError:
        return
    assert scope.room_id == own_room
    assert scope.room_id is not None


# --- coordinator-permission-overrides: Property 2 --------------------------
#
# "The two new permissions never substitute for the matching scope
# permission": for both the read gate and the write gate, the gated
# operation succeeds only when the principal holds the additional
# permission (read.employee_permission / write.employee_permission) AND
# holds at least one matching scope permission (read/write.employee.local
# or .global, with the local one additionally requiring the target's
# subsidiary to match the caller's); holding only one of the two always
# denies.

_read_gate_permissions = st.sets(
    st.sampled_from(
        ["read.employee_permission", "read.employee.local", "read.employee.global"]
    )
)
_write_gate_permissions = st.sets(
    st.sampled_from(
        ["write.employee_permission", "write.employee.local", "write.employee.global"]
    )
)


def _read_gate_succeeds(principal, target_subsidiary_id) -> bool:
    try:
        policy.require_permission_read(principal)
        policy.resolve_scope(principal, "employee", target_subsidiary_id, "read")
        return True
    except AccessDeniedError:
        return False


def _write_gate_succeeds(principal, target_subsidiary_id) -> bool:
    try:
        policy.require_permission_write(principal, target_subsidiary_id)
        return True
    except AccessDeniedError:
        return False


@given(roles, _read_gate_permissions, own_site, site)
def test_read_gate_requires_both_additional_and_scope_permission(
    role, permissions, own, target
):
    """**Validates: Requirements 2.6, 4.3, 4.4, 4.5**"""
    principal = make_principal(role, permissions, subsidiary_id=own)
    has_additional = "read.employee_permission" in permissions
    has_global = "read.employee.global" in permissions
    has_local = "read.employee.local" in permissions and (
        target is None or target == own
    )
    expected = has_additional and (has_global or has_local)
    assert _read_gate_succeeds(principal, target) == expected


@given(roles, _write_gate_permissions, own_site, site)
def test_write_gate_requires_both_additional_and_scope_permission(
    role, permissions, own, target
):
    """**Validates: Requirements 2.6, 6.1, 6.2, 6.3, 6.4, 6.5, 6.6**"""
    principal = make_principal(role, permissions, subsidiary_id=own)
    has_additional = "write.employee_permission" in permissions
    has_global = "write.employee.global" in permissions
    has_local = (
        "write.employee.local" in permissions
        and own is not None
        and target == own
    )
    expected = has_additional and (has_global or has_local)
    assert _write_gate_succeeds(principal, target) == expected


@given(roles, own_site, site)
def test_additional_permission_alone_never_suffices(role, own, target):
    """Holding only the additional permission always denies both gates.

    **Validates: Requirements 2.6, 6.1, 6.2**
    """
    read_principal = make_principal(
        role, {"read.employee_permission"}, subsidiary_id=own
    )
    write_principal = make_principal(
        role, {"write.employee_permission"}, subsidiary_id=own
    )
    assert _read_gate_succeeds(read_principal, target) is False
    assert _write_gate_succeeds(write_principal, target) is False


@given(roles, own_site, site, st.sampled_from(["local", "global"]))
def test_scope_permission_alone_never_suffices(role, own, target, scope_kind):
    """Holding only a scope permission (no additional permission) always
    denies both gates, regardless of how the scope would otherwise resolve.

    **Validates: Requirements 2.6, 6.1, 6.2**
    """
    read_principal = make_principal(
        role, {f"read.employee.{scope_kind}"}, subsidiary_id=own
    )
    write_principal = make_principal(
        role, {f"write.employee.{scope_kind}"}, subsidiary_id=own
    )
    assert _read_gate_succeeds(read_principal, target) is False
    assert _write_gate_succeeds(write_principal, target) is False
