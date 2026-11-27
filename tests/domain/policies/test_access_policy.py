from types import SimpleNamespace

import pytest

from src.domain.errors import AccessDeniedError
from src.domain.models.access import Scope
from src.domain.models.role_name import RoleName
from src.domain.policies import access_policy as policy
from tests.fakes import make_principal

E, C, M, D = (
    RoleName.EMPLOYEE,
    RoleName.COORDINATOR,
    RoleName.MANAGER,
    RoleName.DIRECTOR,
)


def target(subsidiary_id=1, room_id=5, role_name=E):
    return SimpleNamespace(
        subsidiary_id=subsidiary_id, room_id=room_id, role_name=role_name
    )


def test_require():
    policy.require(make_principal(M), "write.employee.local")
    with pytest.raises(AccessDeniedError):
        policy.require(make_principal(E), "write.employee.local")


# --- 3.2 scope resolution ---------------------------------------------------


@pytest.mark.parametrize(
    "permissions, requested, expected",
    [
        (["read.employee.global"], None, Scope(None)),
        (["read.employee.global"], 7, Scope(7)),
        (["read.employee.local"], None, Scope(1)),
        (["read.employee.local"], 1, Scope(1)),
        (["read.employee.local", "read.employee.global"], 7, Scope(7)),
    ],
)
def test_resolve_scope_allowed(permissions, requested, expected):
    p = make_principal(M, permissions=permissions)
    assert policy.resolve_scope(p, "employee", requested) == expected


@pytest.mark.parametrize(
    "permissions, requested",
    [(["read.employee.local"], 2), ([], None), ([], 1)],
)
def test_resolve_scope_denied(permissions, requested):
    p = make_principal(M, permissions=permissions)
    with pytest.raises(AccessDeniedError):
        policy.resolve_scope(p, "employee", requested)


def test_resolve_scope_uses_capability():
    p = make_principal(M)
    assert policy.resolve_scope(p, "employee", capability="write") == Scope(1)
    with pytest.raises(AccessDeniedError):
        policy.resolve_scope(make_principal(C), "employee", capability="write")


# --- 3.3 rows each role sees --------------------------------------------------

LISTS = ["employee", "incident", "capacitation", "employee_capacitation", "report", "coordinator"]
# domain -> roles that may list it
ALLOWED = {
    "employee": {C, M, D},
    "incident": {C, M, D},
    "capacitation": {C, M, D},
    "employee_capacitation": {C, M, D},
    "report": {M, D},
    "coordinator": {M, D},
}


@pytest.mark.parametrize("domain", LISTS)
@pytest.mark.parametrize("role", [E, C, M, D])
def test_list_scope_per_role(domain, role):
    p = make_principal(role, room_id=5)
    if role not in ALLOWED[domain]:
        with pytest.raises(AccessDeniedError):
            policy.resolve_scope(p, domain)
        return
    scope = policy.resolve_scope(p, domain)
    assert scope.subsidiary_id == (None if role is D else 1)
    with_other = lambda: policy.resolve_scope(p, domain, 2)
    if role is D:
        assert with_other().subsidiary_id == 2
    else:
        with pytest.raises(AccessDeniedError):
            with_other()


def test_arco_list_is_director_only():
    for role in (E, C, M):
        with pytest.raises(AccessDeniedError):
            policy.resolve_scope(make_principal(role), "arco_request")
    assert policy.resolve_scope(make_principal(D), "arco_request") == Scope(None)


# --- attendance rows ----------------------------------------------------------


def test_attendance_scope_employee_denied():
    with pytest.raises(AccessDeniedError):
        policy.attendance_scope(make_principal(E), None, None)


def test_attendance_scope_coordinator_own_room_only():
    p = make_principal(C, room_id=5)
    assert policy.attendance_scope(p, None, None) == Scope(1, room_id=5)
    assert policy.attendance_scope(p, 1, 5) == Scope(1, room_id=5)
    with pytest.raises(AccessDeniedError):
        policy.attendance_scope(p, None, 6)
    with pytest.raises(AccessDeniedError):
        policy.attendance_scope(p, 2, None)


def test_attendance_scope_coordinator_without_room_denied():
    with pytest.raises(AccessDeniedError):
        policy.attendance_scope(make_principal(C, room_id=None), None, None)


def test_attendance_scope_manager_site_with_optional_room():
    p = make_principal(M)
    assert policy.attendance_scope(p, None, None) == Scope(1)
    assert policy.attendance_scope(p, None, 9) == Scope(1, room_id=9)
    with pytest.raises(AccessDeniedError):
        policy.attendance_scope(p, 2, None)


def test_attendance_scope_director_any_site_and_room():
    p = make_principal(D)
    assert policy.attendance_scope(p, None, None) == Scope(None)
    assert policy.attendance_scope(p, 2, 9) == Scope(2, room_id=9)


# --- 3.4 write rules ----------------------------------------------------------


@pytest.mark.parametrize("role, ok", [(E, False), (C, True), (M, True), (D, False)])
def test_require_group_attendance(role, ok):
    p = make_principal(role)
    if ok:
        policy.require_group_attendance(p)
    else:
        with pytest.raises(AccessDeniedError):
            policy.require_group_attendance(p)


def test_require_attendance_target_manager():
    p = make_principal(M)
    policy.require_attendance_target(p, target(1, 99))
    with pytest.raises(AccessDeniedError):
        policy.require_attendance_target(p, target(2, 5))


def test_require_attendance_target_coordinator_room():
    p = make_principal(C, room_id=5)
    policy.require_attendance_target(p, target(1, 5))
    with pytest.raises(AccessDeniedError):
        policy.require_attendance_target(p, target(1, 6))
    with pytest.raises(AccessDeniedError):
        policy.require_attendance_target(p, target(1, None))
    with pytest.raises(AccessDeniedError):
        policy.require_attendance_target(p, target(2, 5))


def test_require_attendance_target_director_never_writes():
    with pytest.raises(AccessDeniedError):
        policy.require_attendance_target(make_principal(D), target(1, 5))


@pytest.mark.parametrize("role", [E, C, M, D])
def test_require_site_write_employee(role):
    p = make_principal(role)
    if role is D:
        policy.require_site(p, "employee", "write", 7)
    elif role is M:
        policy.require_site(p, "employee", "write", 1)
        with pytest.raises(AccessDeniedError):
            policy.require_site(p, "employee", "write", 2)
    else:
        with pytest.raises(AccessDeniedError):
            policy.require_site(p, "employee", "write", 1)


def test_require_site_read_incident_other_site_denied():
    p = make_principal(C)
    policy.require_site(p, "incident", "read", 1)
    with pytest.raises(AccessDeniedError):
        policy.require_site(p, "incident", "read", 2)


@pytest.mark.parametrize(
    "role, role_to_assign, site, ok",
    [
        (M, E, 1, True),
        (M, C, 1, True),
        (M, M, 1, False),
        (M, D, 1, False),
        (M, E, 2, False),
        (D, E, 2, True),
        (D, M, 3, True),
        (D, D, 0, True),
        (C, E, 1, False),
        (E, E, 1, False),
    ],
)
def test_require_assignable_role(role, role_to_assign, site, ok):
    p = make_principal(role)
    if ok:
        policy.require_assignable_role(p, role_to_assign, site)
    else:
        with pytest.raises(AccessDeniedError):
            policy.require_assignable_role(p, role_to_assign, site)


def test_require_manageable_uses_target_role_and_site():
    m = make_principal(M)
    policy.require_manageable(m, target(1, role_name=C))
    with pytest.raises(AccessDeniedError):
        policy.require_manageable(m, target(1, role_name=M))
    with pytest.raises(AccessDeniedError):
        policy.require_manageable(m, target(2, role_name=E))
    policy.require_manageable(make_principal(D), target(2, role_name=M))


# --- courses -----------------------------------------------------------------


def test_course_scope():
    for role in (C, M):
        assert policy.course_scope(make_principal(role)) == Scope(
            1, include_foundation=True
        )
        with pytest.raises(AccessDeniedError):
            policy.course_scope(make_principal(role), 2)
    assert policy.course_scope(make_principal(D)) == Scope(None)
    assert policy.course_scope(make_principal(D), 2) == Scope(2)
    with pytest.raises(AccessDeniedError):
        policy.course_scope(make_principal(E))


@pytest.mark.parametrize("course_site, ok", [(1, True), (0, True), (2, False)])
def test_require_course_target(course_site, ok):
    p = make_principal(M)
    if ok:
        policy.require_course_target(p, course_site)
    else:
        with pytest.raises(AccessDeniedError):
            policy.require_course_target(p, course_site)
