"""Incident routes, served by a minimal app wired with in-memory fakes."""
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.application.incident.list.list_usecase import ListIncidentsUseCase
from src.application.incident.record.record_usecase import RecordIncidentUseCase
from src.application.session.authenticate.authenticate_usecase import AuthenticateUseCase
from src.domain.errors import InvalidTokenError
from src.domain.models.incident_type import IncidentType
from src.domain.models.incident_view import IncidentView
from src.domain.models.role_name import RoleName
from src.infrastructure.controllers.http_errors import register_error_handlers
from src.infrastructure.controllers.incident_http import IncidentController
from src.infrastructure.routes.incident import build_incident_router
from tests.fakes import (
    NOW,
    FakeClock,
    FakeEmployeeRepository,
    FakeIncidentQuery,
    FakeIncidentRepository,
    FakeIncidentTypeRepository,
    FakeRevokedTokenCache,
    FakeSubsidiaryRepository,
    FakeTokenIssuer,
    make_employee,
    make_incident,
    make_principal,
)

AUTH = {"Authorization": "Bearer valid"}
BODY = {"incident_type_id": 2, "employee_ids": [11, 10]}


class StubTokens(FakeTokenIssuer):
    def __init__(self, session):
        super().__init__()
        self._session = session

    def verify(self, access_token: str):
        if access_token != "valid":
            raise InvalidTokenError("invalid token")
        return self._session


def make_client(role=RoleName.COORDINATOR, views=()):
    principal = make_principal(role)
    employees = FakeEmployeeRepository(
        make_employee(id=10),
        make_employee(id=11, email="bob@example.com"),
        make_employee(id=20, email="eve@example.com", subsidiary_id=2),
    )
    incidents = FakeIncidentRepository()
    types = FakeIncidentTypeRepository(IncidentType(name="Late arrival", id=2))
    tokens = StubTokens(principal.session)
    auth = AuthenticateUseCase(tokens, FakeRevokedTokenCache(), employees, FakeClock())
    controller = IncidentController(
        RecordIncidentUseCase(employees, types, incidents, FakeClock()),
        ListIncidentsUseCase(FakeIncidentQuery(views), FakeSubsidiaryRepository()),
        auth,
    )
    app = FastAPI()
    register_error_handlers(app)
    app.include_router(build_incident_router(controller))
    return TestClient(app, raise_server_exceptions=False)


def test_record_incident():
    res = make_client().post(
        "/incident",
        json={**BODY, "description": "Spill", "client_uuid": "6f1f4c1e-7d11-4a39-9a43-0f3b9e6c2a10"},
        headers=AUTH,
    )
    assert res.status_code == 201
    assert res.json()["data"]["incident"] == {
        "id": 900,
        "incident_type_id": 2,
        "description": "Spill",
        "employee_ids": [11, 10],
        "registered_by": 10,
        "registered_at": NOW.isoformat(),
        "occurred_at": NOW.isoformat(),
        "subsidiary_id": 1,
        "client_uuid": "6f1f4c1e-7d11-4a39-9a43-0f3b9e6c2a10",
    }


def test_replay_returns_200_with_the_same_incident():
    client = make_client()
    body = {**BODY, "client_uuid": "6f1f4c1e-7d11-4a39-9a43-0f3b9e6c2a10"}
    first = client.post("/incident", json=body, headers=AUTH)
    second = client.post("/incident", json=body, headers=AUTH)
    assert (first.status_code, second.status_code) == (201, 200)
    assert second.json()["data"] == first.json()["data"]


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"incident_type_id": 2},
        {"employee_ids": [11]},
        {"incident_type_id": 2, "employee_ids": []},
        {"incident_type_id": 2, "employee_ids": [11, 11]},
        {**BODY, "description": "x" * 501},
        {**BODY, "client_uuid": "nope"},
        {**BODY, "occurred_at": "yesterday"},
        {**BODY, "occurred_at": "2020-01-01T00:00:00+00:00"},
    ],
)
def test_record_invalid_body(payload):
    res = make_client().post("/incident", json=payload, headers=AUTH)
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "INVALID_REQUEST"


@pytest.mark.parametrize(
    "payload,status,code",
    [
        ({"incident_type_id": 99, "employee_ids": [11]}, 404, "NOT_FOUND"),
        ({"incident_type_id": 2, "employee_ids": [99]}, 404, "NOT_FOUND"),
        ({"incident_type_id": 2, "employee_ids": [20]}, 403, "FORBIDDEN"),
    ],
)
def test_record_business_errors(payload, status, code):
    res = make_client().post("/incident", json=payload, headers=AUTH)
    assert res.status_code == status
    assert res.json()["error"]["code"] == code


@pytest.mark.parametrize("role", [RoleName.EMPLOYEE, RoleName.MANAGER, RoleName.DIRECTOR])
def test_record_is_forbidden_without_the_permission(role):
    res = make_client(role).post("/incident", json=BODY, headers=AUTH)
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "FORBIDDEN"


def test_list_is_forbidden_for_employee():
    assert make_client(RoleName.EMPLOYEE).get("/incident", headers=AUTH).status_code == 403


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer nope"}])
def test_requires_authentication(headers):
    client = make_client()
    for res in (
        client.post("/incident", json=BODY, headers=headers),
        client.get("/incident", headers=headers),
    ):
        assert res.status_code == 401
        assert res.json()["error"]["code"] == "UNAUTHENTICATED"


@pytest.mark.parametrize("role", [RoleName.COORDINATOR, RoleName.MANAGER, RoleName.DIRECTOR])
def test_list_incidents_with_total_and_names(role):
    views = [
        IncidentView(make_incident(id=i), incident_type_name="Late", registered_by_name="Ana")
        for i in (1, 2, 3)
    ]
    res = make_client(role, views).get("/incident?limit=2&offset=1&from=2025-01-01", headers=AUTH)
    assert res.status_code == 200
    data = res.json()["data"]
    assert data["total"] == 3
    assert [i["id"] for i in data["incidents"]] == [2, 3]
    assert data["incidents"][0]["registered_by_name"] == "Ana"
    assert data["incidents"][0]["incident_type_name"] == "Late"


@pytest.mark.parametrize(
    "query", ["limit=0", "limit=x", "from=bad", "employee_id=x", "subsidiary_id=0"]
)
def test_list_invalid_query_is_400(query):
    res = make_client().get(f"/incident?{query}", headers=AUTH)
    assert res.status_code == 400


def test_coordinator_cannot_list_another_site():
    assert make_client().get("/incident?subsidiary_id=2", headers=AUTH).status_code == 403
