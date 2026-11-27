"""Coordinator routes, served by a minimal app wired with in-memory fakes."""
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from src.application.coordinator.incidents.incidents_usecase import (
    CoordinatorIncidentsUseCase,
)
from src.application.coordinator.list.list_usecase import ListCoordinatorsUseCase
from src.application.session.authenticate.authenticate_usecase import AuthenticateUseCase
from src.domain.errors import InvalidTokenError
from src.domain.models.coordinator_summary import CoordinatorSummary
from src.domain.models.employee_view import EmployeeView
from src.domain.models.incident_view import IncidentView
from src.domain.models.role_name import RoleName
from src.infrastructure.controllers.coordinator_http import CoordinatorController
from src.infrastructure.controllers.http_errors import register_error_handlers
from src.infrastructure.routes.coordinator import build_coordinator_router
from tests.fakes import (
    NOW,
    FakeClock,
    FakeCoordinatorQuery,
    FakeEmployeeRepository,
    FakeIncidentQuery,
    FakeRevokedTokenCache,
    FakeSubsidiaryRepository,
    FakeTokenIssuer,
    make_employee,
    make_incident,
    make_principal,
)
AUTH = {"Authorization": "Bearer valid"}
class StubTokens(FakeTokenIssuer):
    def __init__(self, session):
        super().__init__()
        self._session = session
    def verify(self, access_token: str):
        if access_token != "valid":
            raise InvalidTokenError("invalid token")
        return self._session
def make_client(role=RoleName.MANAGER):
    principal = make_principal(role)
    coordinator = make_employee(id=20, role_id=2, email="coord@x.com")
    employees = FakeEmployeeRepository(make_employee(id=10, role_id=3), coordinator)
    summary = CoordinatorSummary(
        employee=EmployeeView(
            employee=coordinator, role_name=RoleName.COORDINATOR,
            role_alias="Lead", personnel_type_name="Staff",
        ),
        incident_count=2,
        last_incident_at=NOW,
    )
    views = [IncidentView(make_incident(id=1, created_by=20), "Late", "Ana")]
    auth = AuthenticateUseCase(
        StubTokens(principal.session), FakeRevokedTokenCache(), employees, FakeClock()
    )
    controller = CoordinatorController(
        ListCoordinatorsUseCase(FakeCoordinatorQuery([summary]), FakeSubsidiaryRepository()),
        CoordinatorIncidentsUseCase(employees, FakeIncidentQuery(views)),
        auth,
    )
    app = FastAPI()
    register_error_handlers(app)
    app.include_router(build_coordinator_router(controller))
    return TestClient(app, raise_server_exceptions=False)
def test_list_coordinators():
    res = make_client().get("/coordinator", headers=AUTH)
    assert res.status_code == 200
    data = res.json()["data"]
    assert data["total"] == 1
    item = data["coordinators"][0]
    assert item["id"] == 20 and item["role_alias"] == "Lead"
    assert item["incident_count"] == 2 and item["last_incident_at"] == NOW.isoformat()
def test_list_coordinator_incidents():
    res = make_client().get("/coordinator/20/incident", headers=AUTH)
    assert res.status_code == 200
    data = res.json()["data"]
    assert data["total"] == 1 and data["incidents"][0]["registered_by"] == 20
    assert data["incidents"][0]["incident_type_name"] == "Late"
@pytest.mark.parametrize("path", ["/coordinator", "/coordinator/20/incident"])
@pytest.mark.parametrize("role", [RoleName.COORDINATOR, RoleName.EMPLOYEE])
def test_denied_roles_get_403(path, role):
    res = make_client(role).get(path, headers=AUTH)
    assert res.status_code == 403 and res.json()["error"]["code"] == "FORBIDDEN"
def test_unknown_coordinator_is_404_and_bad_page_is_400():
    client = make_client()
    assert client.get("/coordinator/99/incident", headers=AUTH).status_code == 404
    assert client.get("/coordinator?limit=0", headers=AUTH).status_code == 400
def test_requires_a_token():
    assert make_client().get("/coordinator").status_code == 401
def test_routes_declare_their_permission():
    app = make_client().app
    spec = app.openapi()
    assert spec["paths"]["/coordinator"]["get"]["x-permission"] == "read.coordinator.*"
    assert spec["paths"]["/coordinator/{coordinator_id}/incident"]["get"][
        "x-permission"
    ] == "read.coordinator.*"
