from src.domain.models.subsidiary import Subsidiary
from src.infrastructure.controllers.subsidiary_http import _subsidiary_to_dict


def test_dto_includes_coordinates():
    site = Subsidiary(1, "Norte", "America/Monterrey", 25.6866, -100.3161)
    assert _subsidiary_to_dict(site) == {
        "id": 1,
        "name": "Norte",
        "timezone": "America/Monterrey",
        "latitude": 25.6866,
        "longitude": -100.3161,
        "direction": None,
    }


def test_dto_coordinates_are_null_when_unset():
    dto = _subsidiary_to_dict(Subsidiary(1, "Norte", "America/Mexico_City"))
    assert dto["latitude"] is None and dto["longitude"] is None


def test_dto_includes_direction():
    site = Subsidiary(1, "Norte", "America/Monterrey", direction="Av. Constitucion 100")
    assert _subsidiary_to_dict(site)["direction"] == "Av. Constitucion 100"
