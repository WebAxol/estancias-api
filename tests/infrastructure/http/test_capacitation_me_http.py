"""Routes of /capacitation/me, wired with fakes (no database)."""
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.application.capacitation.me.complete.complete_usecase import (
    CompleteMyAssignmentUseCase,
)
from src.application.capacitation.me.get.get_usecase import GetMyAssignmentUseCase
from src.application.capacitation.me.list.list_usecase import ListMyAssignmentsUseCase
from src.application.session.authenticate.authenticate_usecase import AuthenticateUseCase
from src.domain.models.role_name import RoleName
from src.infrastructure.controllers.capacitation_http import CapacitationController
from src.infrastructure.controllers.http_errors import register_error_handlers
from src.infrastructure.routes.capacitation import build_capacitation_router
from tests.application.capacitation.assign.test_assign_usecase import make_assignment
from tests.fakes import (
    FakeClock,
    FakeEmployeeCapacitationRepository,
    FakeEmployeeRepository,
    FakeRevokedTokenCache,
    FakeTokenIssuer,
    make_capacitation,
    make_employee,
    make_principal,
)

AUTH = {"Authorization": "Bearer x"}


class StubTokens(FakeTokenIssuer):
    def __init__(self, session):
        super().__init__()
        self._session = session

    def verify(self, access_token):
        return self._session


@pytest.fixture
def client():
    principal = make_principal(RoleName.EMPLOYEE, employee_id=10)
    employees = FakeEmployeeRepository(make_employee(id=10))
    clock = FakeClock()
    assignments = FakeEmployeeCapacitationRepository(
        make_assignment(id=1, employee_id=10),
        make_assignment(id=2, employee_id=11),
        employees=[make_employee(id=10), make_employee(id=11, email="b@example.com")],
        capacitations=[make_capacitation(id=3)],
    )
    tokens = StubTokens(principal.session)
    controller = CapacitationController(
        None, None, None, None, None,
        ListMyAssignmentsUseCase(assignments, clock),
        GetMyAssignmentUseCase(assignments, clock),
        CompleteMyAssignmentUseCase(assignments, clock),
        AuthenticateUseCase(tokens, FakeRevokedTokenCache(), employees, clock),
    )
    app = FastAPI()
    register_error_handlers(app)
    app.include_router(build_capacitation_router(controller))
    return TestClient(app)


def test_list_get_and_complete_flow(client):
    listed = client.get("/capacitation/me", headers=AUTH)
    assert [a["id"] for a in listed.json()["data"]["assignments"]] == [1]
    assert client.get("/capacitation/me/1", headers=AUTH).status_code == 200
    done = client.post("/capacitation/me/1/completion", headers=AUTH)
    assert done.status_code == 200
    assert done.json()["data"]["assignment"]["is_pending"] is False
    assert client.post("/capacitation/me/1/completion", headers=AUTH).status_code == 409
    assert client.get("/capacitation/me", headers=AUTH).json()["data"]["assignments"] == []
    everything = client.get("/capacitation/me?pending=false", headers=AUTH)
    assert len(everything.json()["data"]["assignments"]) == 1


def test_other_employees_assignment_is_404_and_bad_input_400(client):
    assert client.get("/capacitation/me/2", headers=AUTH).status_code == 404
    assert client.post("/capacitation/me/2/completion", headers=AUTH).status_code == 404
    assert client.get("/capacitation/me/abc", headers=AUTH).status_code == 400
    assert client.get("/capacitation/me?pending=maybe", headers=AUTH).status_code == 400


def test_requires_authentication(client):
    assert client.get("/capacitation/me").status_code == 401
