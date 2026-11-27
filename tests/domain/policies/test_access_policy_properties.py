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
