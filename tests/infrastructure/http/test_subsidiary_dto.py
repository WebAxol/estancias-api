import json

from src.domain.models.manager_summary import ManagerSummary
from src.domain.models.subsidiary import Subsidiary
from tests.fakes import make_principal
from src.infrastructure.controllers.subsidiary_http import (
    SubsidiaryController,
    _subsidiary_to_dict,
)


def test_dto_includes_coordinates():
    site = Subsidiary(1, "Norte", "America/Monterrey", 25.6866, -100.3161)
    assert _subsidiary_to_dict(site) == {
        "id": 1,
        "name": "Norte",
        "timezone": "America/Monterrey",
        "latitude": 25.6866,
        "longitude": -100.3161,
        "direction": None,
        "manager": None,
    }


def test_dto_coordinates_are_null_when_unset():
    dto = _subsidiary_to_dict(Subsidiary(1, "Norte", "America/Mexico_City"))
    assert dto["latitude"] is None and dto["longitude"] is None


def test_dto_includes_direction():
    site = Subsidiary(1, "Norte", "America/Monterrey", direction="Av. Constitucion 100")
    assert _subsidiary_to_dict(site)["direction"] == "Av. Constitucion 100"


MANAGER = ManagerSummary(7, "Ana Lopez", "ana@example.com")
MANAGER_DICT = {"id": 7, "name": "Ana Lopez", "email": "ana@example.com"}


class _Stub:
    """Use case or authenticator stand-in returning a fixed value."""

    def __init__(self, result=None):
        self._result = result

    def execute(self, command):
        return self._result


def _controller(list_result=None, get_result=None) -> SubsidiaryController:
    return SubsidiaryController(
        _Stub(list_result),
        _Stub(get_result),
        _Stub(),
        _Stub(),
        _Stub(),
        _Stub(make_principal()),
    )


def _body(response) -> dict:
    return json.loads(response.body)


def test_dto_manager_is_object_when_present():
    site = Subsidiary(1, "Norte", "America/Monterrey", manager=MANAGER)
    assert _subsidiary_to_dict(site)["manager"] == MANAGER_DICT


def test_dto_manager_is_null_when_absent():
    dto = _subsidiary_to_dict(Subsidiary(1, "Norte", "America/Monterrey"))
    assert "manager" in dto and dto["manager"] is None


def test_list_response_serializes_manager_object_and_null():
    with_manager = Subsidiary(1, "Norte", "America/Monterrey", manager=MANAGER)
    without = Subsidiary(2, "Sur", "America/Monterrey")
    response = _controller(list_result=[with_manager, without]).list("Bearer t")
    items = _body(response)["data"]["subsidiaries"]
    assert items[0]["manager"] == MANAGER_DICT
    assert items[1]["manager"] is None


def test_get_response_serializes_manager_object():
    site = Subsidiary(1, "Norte", "America/Monterrey", manager=MANAGER)
    response = _controller(get_result=site).get("Bearer t")
    assert _body(response)["data"]["subsidiary"]["manager"] == MANAGER_DICT


def test_get_response_serializes_manager_null():
    site = Subsidiary(1, "Norte", "America/Monterrey")
    response = _controller(get_result=site).get("Bearer t")
    subsidiary = _body(response)["data"]["subsidiary"]
    assert "manager" in subsidiary and subsidiary["manager"] is None


# Feature: subsidiary-manager-retrieval, Property 3: Manager serialization
# round-trips the summary fields
# **Validates: Requirements 4.1, 4.2**
from hypothesis import given, settings, strategies as st

_manager_strategy = st.builds(
    ManagerSummary,
    id=st.integers(min_value=1, max_value=2**31 - 1),
    name=st.text(min_size=1, max_size=60),
    email=st.emails(),
)


@settings(max_examples=100)
@given(
    manager=st.one_of(st.none(), _manager_strategy),
    site_id=st.integers(min_value=1, max_value=2**31 - 1),
    name=st.text(min_size=1, max_size=40),
)
def test_property_manager_serialization_round_trips(manager, site_id, name):
    site = Subsidiary(site_id, name, "America/Monterrey", manager=manager)
    dto = _subsidiary_to_dict(site)
    assert "manager" in dto
    if manager is None:
        assert dto["manager"] is None
    else:
        assert dto["manager"] == {
            "id": manager.id,
            "name": manager.name,
            "email": manager.email,
        }
        assert set(dto["manager"]) == {"id", "name", "email"}


# Feature: subsidiary-manager-retrieval, Property 4: Existing subsidiary fields
# are preserved
# **Validates: Requirements 5.1**
@settings(max_examples=100)
@given(
    manager=st.one_of(st.none(), _manager_strategy),
    site_id=st.integers(min_value=1, max_value=2**31 - 1),
    name=st.text(min_size=1, max_size=40),
    timezone=st.text(min_size=1, max_size=40),
    latitude=st.one_of(st.none(), st.floats(-90, 90, allow_nan=False)),
    longitude=st.one_of(st.none(), st.floats(-180, 180, allow_nan=False)),
    direction=st.one_of(st.none(), st.text(max_size=80)),
)
def test_property_existing_fields_preserved(
    manager, site_id, name, timezone, latitude, longitude, direction
):
    site = Subsidiary(
        site_id,
        name,
        timezone,
        latitude,
        longitude,
        direction=direction,
        manager=manager,
    )
    dto = _subsidiary_to_dict(site)
    assert dto["id"] == site_id
    assert dto["name"] == name
    assert dto["timezone"] == timezone
    assert dto["latitude"] == latitude
    assert dto["longitude"] == longitude
    assert dto["direction"] == direction
