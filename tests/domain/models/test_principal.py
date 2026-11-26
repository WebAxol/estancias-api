from src.domain.models.principal import Principal, RoleName
from tests.fakes import make_principal


def test_has_and_shortcuts():
    p = make_principal(role=RoleName.MANAGER, room_id=5)
    assert isinstance(p, Principal)
    assert p.has("write.employee.local")
    assert not p.has("write.employee.global")
    assert p.role_name is RoleName.MANAGER
    assert p.employee_id == 10
    assert p.subsidiary_id == 1
    assert p.room_id == 5
    assert "read.report.local" in p.permissions


def test_director_has_no_subsidiary_and_only_global_permissions():
    p = make_principal(role=RoleName.DIRECTOR)
    assert p.subsidiary_id is None
    assert not any(x.endswith(".local") for x in p.permissions)


def test_permissions_override():
    p = make_principal(permissions=["read.attendance.local"], subsidiary_id=7)
    assert p.permissions == frozenset({"read.attendance.local"})
    assert p.subsidiary_id == 7
