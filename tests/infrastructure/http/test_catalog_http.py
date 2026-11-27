"""Catalog routes and /employee/me/schedule, wired with fakes (no database)."""
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from src.application.catalog.list.list_usecase import ListCatalogUseCase
from src.application.employee.schedule.read.read_usecase import ReadMyScheduleUseCase
from src.application.session.authenticate.authenticate_usecase import AuthenticateUseCase
from src.domain.models.catalog import CatalogItem, CatalogKind
from src.domain.models.role_name import RoleName
from src.infrastructure.controllers.catalog_http import CatalogController
from src.infrastructure.controllers.employee_http import EmployeeController
from src.infrastructure.controllers.http_errors import register_error_handlers
from src.infrastructure.routes.catalog import build_catalog_router
from src.infrastructure.routes.employee import build_employee_router
from tests.application.employee.schedule.read.test_read_usecase import make_schedule
from tests.fakes import (
    FakeCatalogQuery,
    FakeClock,
    FakeEmployeeRepository,
    FakeRevokedTokenCache,
    FakeScheduleRepository,
    FakeTokenIssuer,
    make_employee,
    make_principal,
)
class StubTokens(FakeTokenIssuer):
    def __init__(self, session):
        super().__init__()
        self._session = session
    def verify(self, access_token):
        return self._session
AUTH = {"Authorization": "Bearer x"}
def make_client(schedule_id=4, role=RoleName.EMPLOYEE):
    principal = make_principal(role)
    employees = FakeEmployeeRepository(make_employee(id=10, schedule_id=schedule_id))
    schedules = FakeScheduleRepository(make_schedule(4))
    tokens = StubTokens(principal.session)
    auth = AuthenticateUseCase(tokens, FakeRevokedTokenCache(), employees, FakeClock())
    catalogs = FakeCatalogQuery(
        {
            CatalogKind.ROLES: [CatalogItem(1, "Employee", "d")],
            CatalogKind.PERSONNEL_TYPES: [CatalogItem(0, "Unspecified")],
            CatalogKind.INCIDENT_TYPES: [CatalogItem(2, "Late arrival")],
        }
    )
    employee_controller = EmployeeController(
        None, None, None, None, tokens, None, auth, None, None,
        ReadMyScheduleUseCase(employees, schedules),
    )
    app = FastAPI()
    register_error_handlers(app)
    app.include_router(build_catalog_router(CatalogController(ListCatalogUseCase(catalogs, schedules), auth)))
    app.include_router(build_employee_router(employee_controller))
    return TestClient(app)
@pytest.mark.parametrize("role", list(RoleName))
def test_catalogs_are_readable_by_every_role(role):
    client = make_client(role=role)
    assert client.get("/role", headers=AUTH).json()["data"]["roles"] == [
        {"id": 1, "name": "Employee", "description": "d"}
    ]
    assert client.get("/personnel-type", headers=AUTH).json()["data"]["personnel_types"][0]["id"] == 0
    assert client.get("/incident/type", headers=AUTH).json()["data"]["incident_types"] == [
        {"id": 2, "name": "Late arrival", "description": None}
    ]
    schedules = client.get("/schedule", headers=AUTH).json()["data"]["schedules"]
    assert schedules == [
        {"id": 4, "name": "Morning",
         "days": [{"day": "Mo", "entry_time": "06:00:00", "exit_time": "14:00:00"}]}
    ]
@pytest.mark.parametrize("path", ["/role", "/personnel-type", "/schedule", "/employee/me/schedule"])
def test_missing_token_is_401(path):
    assert make_client().get(path).status_code == 401
def test_my_schedule_returns_schedule():
    data = make_client().get("/employee/me/schedule", headers=AUTH).json()["data"]
    assert data["schedule"]["name"] == "Morning"
def test_my_schedule_is_empty_without_schedule():
    response = make_client(schedule_id=None).get("/employee/me/schedule", headers=AUTH)
    assert response.status_code == 200
    assert response.json()["data"] == {"schedule": None}
