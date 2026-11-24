"""Incident routes, served by a minimal app wired with in-memory fakes."""
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.application.incident.list.list_usecase import ListIncidentsUseCase
from src.application.incident.record.record_usecase import RecordIncidentUseCase
from src.domain.models.incident_type import IncidentType
from src.infrastructure.controllers.http_errors import register_error_handlers
from src.infrastructure.controllers.incident_http import IncidentController
from src.infrastructure.routes.incident import build_incident_router
from tests.fakes import (
    FakeClock,
    FakeEmployeeRepository,
    FakeIncidentRepository,
    FakeIncidentTypeRepository,
    FakeRevokedTokenCache,
    FakeTokenIssuer,
    NOW,
    make_employee,
    make_session,
)


class StubTokens(FakeTokenIssuer):
    """Accepts the token `valid` as the session of employee 10."""

    def verify(self, access_token: str):
        from src.domain.errors import InvalidTokenError

        if access_token != "valid":
            raise InvalidTokenError("invalid token")
        return make_session()


@pytest.fixture
def client():
    employees = FakeEmployeeRepository(
        make_employee(id=10),
        make_employee(id=11, email="bob@example.com"),
        make_employee(id=20, email="eve@example.com", subsidiary_id=2),
    )
    incidents = FakeIncidentRepository(
        subsidiary_by_employee={10: 1, 11: 1, 20: 2}
    )
    types = FakeIncidentTypeRepository(IncidentType(name="Late arrival", id=2))
    revoked, clock = FakeRevokedTokenCache(), FakeClock()
    controller = IncidentController(
        RecordIncidentUseCase(employees, types, incidents, revoked, clock),
        ListIncidentsUseCase(employees, incidents, revoked, clock),
        StubTokens(),
    )
    app = FastAPI()
    register_error_handlers(app)
    app.include_router(build_incident_router(controller))
    return TestClient(app, raise_server_exceptions=False)


AUTH = {"Authorization": "Bearer valid"}
BODY = {"incident_type_id": 2, "employee_ids": [11, 10]}


def test_record_incident(client):
    res = client.post("/incident", json=BODY, headers=AUTH)

    assert res.status_code == 201
    body = res.json()
    assert body["success"] is True
    assert body["data"]["incident"] == {
        "id": 900,
        "incident_type_id": 2,
        "employee_ids": [11, 10],
        "registered_by": 10,
        "registered_at": NOW.isoformat(),
    }


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"incident_type_id": 2},
        {"employee_ids": [11]},
        {"incident_type_id": 2, "employee_ids": []},
        {"incident_type_id": 2, "employee_ids": "11"},
        {"incident_type_id": 2, "employee_ids": [11, 11]},
        {"incident_type_id": "2", "employee_ids": [11]},
    ],
)
def test_record_invalid_body(client, payload):
    res = client.post("/incident", json=payload, headers=AUTH)
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "INVALID_REQUEST"


def test_record_non_object_body(client):
    assert client.post("/incident", json=[1], headers=AUTH).status_code == 400


@pytest.mark.parametrize(
    "payload,status,code",
    [
        ({"incident_type_id": 99, "employee_ids": [11]}, 404, "NOT_FOUND"),
        ({"incident_type_id": 2, "employee_ids": [99]}, 404, "NOT_FOUND"),
        ({"incident_type_id": 2, "employee_ids": [20]}, 403, "FORBIDDEN"),
    ],
)
def test_record_business_errors(client, payload, status, code):
    res = client.post("/incident", json=payload, headers=AUTH)
    assert res.status_code == status
    assert res.json()["error"]["code"] == code


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer nope"}])
def test_requires_authentication(client, headers):
    for res in (
        client.post("/incident", json=BODY, headers=headers),
        client.get("/incident", headers=headers),
    ):
        assert res.status_code == 401
        assert res.json()["error"]["code"] == "UNAUTHENTICATED"


def test_list_incidents_of_callers_subsidiary(client):
    assert client.get("/incident", headers=AUTH).json()["data"] == {"incidents": []}

    client.post("/incident", json=BODY, headers=AUTH)
    res = client.get("/incident", headers=AUTH)

    assert res.status_code == 200
    incidents = res.json()["data"]["incidents"]
    assert [i["id"] for i in incidents] == [900]
    assert incidents[0]["employee_ids"] == [11, 10]
