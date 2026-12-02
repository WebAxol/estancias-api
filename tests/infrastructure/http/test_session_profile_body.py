from src.domain.models.profile import Profile
from src.domain.models.role_name import RoleName
from src.domain.models.subsidiary import Subsidiary
from src.infrastructure.controllers.session_http import _profile_body


def make_profile(subsidiary):
    return Profile(
        employee_id=10, name="Ana", email="ana@example.com", role_id=2,
        role_name=RoleName.COORDINATOR, role_alias=None,
        subsidiary_id=None if subsidiary is None else subsidiary.id,
        room_id=None, permissions=frozenset(), subsidiary=subsidiary,
    )


def test_body_includes_full_subsidiary():
    site = Subsidiary(2, "Norte", "America/Monterrey", 25.6866, -100.3161)
    assert _profile_body(make_profile(site))["subsidiary"] == {
        "id": 2,
        "name": "Norte",
        "timezone": "America/Monterrey",
        "latitude": 25.6866,
        "longitude": -100.3161,
        "direction": None,
    }


def test_body_subsidiary_is_null_without_site():
    body = _profile_body(make_profile(None))
    assert "subsidiary" in body and body["subsidiary"] is None
