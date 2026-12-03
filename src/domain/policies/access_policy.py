"""Authorization rules (requirements 3.2 to 3.4).

Every function is pure: it reads only the Principal and the values passed in,
and raises AccessDeniedError when the rule is not met. Checking that a
requested site or a target exists is the use case's job (404).
"""

from typing import Protocol

from src.domain.errors import AccessDeniedError
from src.domain.models.access import Scope
from src.domain.models.principal import Principal
from src.domain.models.role_name import RoleName

FOUNDATION_SUBSIDIARY_ID = 0

_LOCAL_ASSIGNABLE_ROLES = frozenset({RoleName.EMPLOYEE, RoleName.COORDINATOR})


class _HasSite(Protocol):
    subsidiary_id: int | None


class _HasSiteAndRoom(Protocol):
    subsidiary_id: int | None
    room_id: int | None


class _HasSiteAndRoleName(Protocol):
    subsidiary_id: int | None
    role_name: RoleName


def _denied() -> AccessDeniedError:
    # One message for every denial, so it never reveals whether a target exists.
    return AccessDeniedError("access denied")


def require(principal: Principal, permission: str) -> None:
    """AccessDeniedError when the principal lacks the permission."""
    if not principal.has(permission):
        raise _denied()


def _permissions(domain: str, capability: str) -> tuple[str, str]:
    return f"{capability}.{domain}.global", f"{capability}.{domain}.local"


def resolve_scope(
    principal: Principal,
    domain: str,
    requested_subsidiary_id: int | None = None,
    capability: str = "read",
) -> Scope:
    """Requirement 3.2. The global permission wins over the local one."""
    global_permission, local_permission = _permissions(domain, capability)
    if principal.has(global_permission):
        return Scope(subsidiary_id=requested_subsidiary_id)
    if principal.has(local_permission):
        own = principal.subsidiary_id
        if requested_subsidiary_id is None or requested_subsidiary_id == own:
            return Scope(subsidiary_id=own)
    raise _denied()


def require_site(
    principal: Principal,
    domain: str,
    capability: str,
    target_subsidiary_id: int | None,
) -> None:
    """Requirement 3.4: a write on a target that belongs to a site."""
    global_permission, local_permission = _permissions(domain, capability)
    if principal.has(global_permission):
        return
    if (
        principal.has(local_permission)
        and principal.subsidiary_id is not None
        and target_subsidiary_id == principal.subsidiary_id
    ):
        return
    raise _denied()


def attendance_scope(
    principal: Principal,
    requested_subsidiary_id: int | None = None,
    requested_room_id: int | None = None,
) -> Scope:
    """resolve_scope for attendance, plus the room rules of requirement 3.3."""
    scope = resolve_scope(principal, "attendance", requested_subsidiary_id)
    if principal.role_name is RoleName.COORDINATOR:
        if principal.room_id is None:
            raise _denied()
        if requested_room_id is not None and requested_room_id != principal.room_id:
            raise _denied()
        return Scope(subsidiary_id=scope.subsidiary_id, room_id=principal.room_id)
    return Scope(subsidiary_id=scope.subsidiary_id, room_id=requested_room_id)


def require_group_attendance(principal: Principal) -> None:
    """write.attendance.local and role Coordinator or Manager (R7.5)."""
    require(principal, "write.attendance.local")
    if principal.role_name not in (RoleName.COORDINATOR, RoleName.MANAGER):
        raise _denied()


def require_attendance_target(principal: Principal, target: _HasSiteAndRoom) -> None:
    """The target is in the caller's site, and for a Coordinator in their room."""
    if principal.subsidiary_id is None or target.subsidiary_id != principal.subsidiary_id:
        raise _denied()
    if principal.role_name is RoleName.COORDINATOR and (
        principal.room_id is None or target.room_id != principal.room_id
    ):
        raise _denied()


def require_permission_read(principal: Principal) -> None:
    """Requirement 4.3: the additional read gate for employee permissions.

    Scope-independent: only checks the unscoped read.employee_permission
    permission. The scope itself still comes from read.employee.local/.global,
    checked separately by resolve_scope at the call site.
    """
    require(principal, "read.employee_permission")


def require_permission_write(
    principal: Principal, target_subsidiary_id: int | None
) -> None:
    """Requirement 6.1, 6.2, 6.6: the additional write gate for employee
    permissions, composed with the existing site rule.

    write.employee_permission gates first; the scope then comes only from
    write.employee.local/.global via require_site (6.9, 6.10), never from
    write.employee_permission itself.
    """
    require(principal, "write.employee_permission")
    require_site(principal, "employee", "write", target_subsidiary_id)


def permissions_not_overridable(
    permission_names: frozenset[str], overridable_permissions: frozenset[str]
) -> frozenset[str]:
    """Requirement 12.1, 12.3: the subset of permission_names that is not
    Overridable. Pure set difference — the caller has already fetched
    overridable_permissions for the target's specific role_id via
    RoleRepository.overridable_permissions_for(role_id), the same way
    require_site takes an already-resolved target_subsidiary_id instead of
    fetching it itself. Empty result means every submitted name is deniable."""
    return frozenset(permission_names) - overridable_permissions


def require_assignable_role(
    principal: Principal, role_name: RoleName, target_subsidiary_id: int | None
) -> None:
    """Requirement 3.4, role assignment rule."""
    if principal.has("write.employee.global"):
        return
    if (
        principal.has("write.employee.local")
        and role_name in _LOCAL_ASSIGNABLE_ROLES
        and principal.subsidiary_id is not None
        and target_subsidiary_id == principal.subsidiary_id
    ):
        return
    raise _denied()


def require_manageable(principal: Principal, target: _HasSiteAndRoleName) -> None:
    """Update, terminate, reinstate: the assignment rule on the target's current role and site."""
    require_assignable_role(principal, target.role_name, target.subsidiary_id)


def course_scope(
    principal: Principal, requested_subsidiary_id: int | None = None
) -> Scope:
    """resolve_scope for courses. Local callers also see Foundation-wide courses."""
    scope = resolve_scope(principal, "capacitation", requested_subsidiary_id)
    if principal.has("read.capacitation.global"):
        return scope
    return Scope(subsidiary_id=scope.subsidiary_id, include_foundation=True)


def require_course_target(principal: Principal, course_subsidiary_id: int) -> None:
    """Assign: a course of the caller's site, or a Foundation-wide one."""
    if course_subsidiary_id == FOUNDATION_SUBSIDIARY_ID:
        return
    if (
        principal.subsidiary_id is not None
        and course_subsidiary_id == principal.subsidiary_id
    ):
        return
    raise _denied()
