"""Routes of /attendance/me, wired with fakes (no database)."""
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.application.attendance.me.arrive.arrive_usecase import ArriveSelfUseCase
from src.application.attendance.me.exit.exit_usecase import ExitSelfUseCase
from src.application.attendance.me.list.list_usecase import ListMyAttendanceUseCase
from src.application.session.authenticate.authenticate_usecase import AuthenticateUseCase
from src.infrastructure.controllers.attendance_http import AttendanceController
from src.infrastructure.controllers.http_errors import register_error_handlers
from src.infrastructure.routes.attendance import build_attendance_router
from tests.fakes import (
    FakeAttendanceRepository,
    FakeClock,
    FakeEmployeeRepository,
    FakeRevokedTokenCache,
    FakeScheduleRepository,
    FakeSubsidiaryRepository,
    FakeTokenIssuer,
    NOW,
    make_employee,
    make_principal,
)


class StubTokens(FakeTokenIssuer):
    def __init__(self, session):
        super().__init__()
        self._session = session

    def verify(self, access_token):
        return self._session


def make_client(role):
    from src.domain.models.role_name import RoleName

    principal = make_principal(RoleName(role) if isinstance(role, str) else role)
    employees = FakeEmployeeRepository(make_employee(id=10))
    clock, subsidiaries = FakeClock(), FakeSubsidiaryRepository()
    attendances = FakeAttendanceRepository()
    tokens = StubTokens(principal.session)
    controller = AttendanceController(
        None,
        None,
        tokens,
        ArriveSelfUseCase(employees, subsidiaries, FakeScheduleRepository(), attendances, clock),
        ExitSelfUseCase(employees, subsidiaries, attendances, clock),
        ListMyAttendanceUseCase(employees, subsidiaries, attendances, clock),
        AuthenticateUseCase(tokens, FakeRevokedTokenCache(), employees, clock),
        None,
    )
    app = FastAPI()
    register_error_handlers(app)
    app.include_router(build_attendance_router(controller))
    return TestClient(app)


AUTH = {"Authorization": "Bearer x"}


@pytest.fixture
def client():
    from src.domain.models.role_name import RoleName

    return make_client(RoleName.EMPLOYEE)


def test_arrive_exit_and_list_flow(client):
    first = client.post("/attendance/me", headers=AUTH, json={})
    assert first.status_code == 201
    assert first.json()["data"]["attendance"]["status"] == "ON_TIME"
    assert first.json()["data"]["schedule_missing"] is True

    assert client.post("/attendance/me", headers=AUTH, json={}).status_code == 409
    assert client.post("/attendance/me/exit", headers=AUTH, json={}).status_code == 201
    assert client.post("/attendance/me/exit", headers=AUTH, json={}).status_code == 409

    listed = client.get("/attendance/me", headers=AUTH)
    assert [a["status"] for a in listed.json()["data"]["attendances"]] == ["ON_TIME", "EXITED"]


def test_replayed_client_uuid_returns_200(client):
    body = {"client_uuid": str(uuid4()), "occurred_at": NOW.isoformat()}
    assert client.post("/attendance/me", headers=AUTH, json=body).status_code == 201
    replay = client.post("/attendance/me", headers=AUTH, json=body)
    assert replay.status_code == 200
    assert replay.json()["data"]["attendance"]["client_uuid"] == body["client_uuid"]


def test_exit_without_arrival_is_409(client):
    assert client.post("/attendance/me/exit", headers=AUTH, json={}).status_code == 409


@pytest.mark.parametrize(
    "body", [{"occurred_at": "yesterday"}, {"client_uuid": "nope"}, {"occurred_at": "2025-01-01T12:00:00"}]
)
def test_invalid_body_is_400(client, body):
    assert client.post("/attendance/me", headers=AUTH, json=body).status_code == 400


def test_invalid_date_is_400(client):
    assert client.get("/attendance/me?date=01-01-2025", headers=AUTH).status_code == 400


def test_missing_token_is_401(client):
    assert client.post("/attendance/me", json={}).status_code == 401
    assert client.get("/attendance/me").status_code == 401


def test_director_without_permission_gets_403():
    from src.domain.models.role_name import RoleName

    client = make_client(RoleName.DIRECTOR)
    assert client.post("/attendance/me", headers=AUTH, json={}).status_code == 403
    assert client.post("/attendance/me/exit", headers=AUTH, json={}).status_code == 403


def make_group_client(role):
    from src.application.attendance.exit.exit_usecase import ExitAttendanceUseCase
    from src.application.attendance.record.record_usecase import RecordAttendanceUseCase
    principal = make_principal(role, subsidiary_id=1, room_id=1)
    employees = FakeEmployeeRepository(
        make_employee(id=10, subsidiary_id=1, room_id=1),
        make_employee(id=11, email="b@x.com", subsidiary_id=1, room_id=1),
    )
    clock, subsidiaries = FakeClock(), FakeSubsidiaryRepository()
    attendances = FakeAttendanceRepository()
    tokens = StubTokens(principal.session)
    controller = AttendanceController(
        RecordAttendanceUseCase(employees, subsidiaries, attendances, clock),
        None,
        tokens,
        None,
        None,
        None,
        AuthenticateUseCase(tokens, FakeRevokedTokenCache(), employees, clock),
        ExitAttendanceUseCase(employees, subsidiaries, attendances, clock),
    )
    app = FastAPI()
    register_error_handlers(app)
    app.include_router(build_attendance_router(controller))
    return TestClient(app)


def test_group_record_and_exit_flow_with_replay():
    from src.domain.models.role_name import RoleName
    client = make_group_client(RoleName.COORDINATOR)
    record = {"records": [{"employee_id": 11, "status": "ABSENT", "reason": "sick", "client_uuid": str(uuid4())}]}
    assert client.post("/attendance", headers=AUTH, json=record).status_code == 201
    replay = client.post("/attendance", headers=AUTH, json=record)
    assert replay.status_code == 200
    assert replay.json()["data"]["duplicates"] == [11]
    assert client.post("/attendance", headers=AUTH, json={"records": [{"employee_id": 11, "status": "ABSENT"}]}).status_code == 400
    assert client.post("/attendance/exit", headers=AUTH, json={"employee_ids": [11]}).status_code == 409
    assert client.post("/attendance/exit", headers=AUTH, json={"employee_ids": "x"}).status_code == 400


def test_employee_gets_403_on_group_endpoints():
    from src.domain.models.role_name import RoleName
    client = make_group_client(RoleName.EMPLOYEE)
    body = {"records": [{"employee_id": 11, "status": "ON_TIME"}]}
    assert client.post("/attendance", headers=AUTH, json=body).status_code == 403
    assert client.post("/attendance/exit", headers=AUTH, json={"employee_ids": [11]}).status_code == 403


def make_history_client(role):
    from src.application.attendance.history.history_usecase import AttendanceHistoryUseCase
    from src.domain.models.attendance_view import AttendanceView
    from tests.fakes import FakeAttendanceQuery, make_attendance

    principal = make_principal(role, subsidiary_id=1, room_id=1)
    employees = FakeEmployeeRepository(make_employee(id=10, subsidiary_id=1, room_id=1))
    clock = FakeClock()
    tokens = StubTokens(principal.session)
    rows = [AttendanceView(make_attendance(employee_id=10), "Eve", "Ana")]
    controller = AttendanceController(
        None, None, tokens, None, None, None,
        AuthenticateUseCase(tokens, FakeRevokedTokenCache(), employees, clock),
        None,
        AttendanceHistoryUseCase(FakeAttendanceQuery(history=rows), FakeSubsidiaryRepository()),
    )
    app = FastAPI()
    register_error_handlers(app)
    app.include_router(build_attendance_router(controller))
    return TestClient(app)


RANGE = "from=2025-01-01&to=2025-01-31"


def test_history_returns_audit_fields_and_total():
    from src.domain.models.role_name import RoleName

    client = make_history_client(RoleName.MANAGER)
    response = client.get(f"/attendance/history?{RANGE}&status=ON_TIME", headers=AUTH)
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["total"] == 1
    row = data["attendances"][0]
    assert (row["employee_name"], row["registered_by"], row["registered_by_name"]) == ("Eve", 10, "Ana")


@pytest.mark.parametrize(
    "query",
    [
        "",
        "from=2025-01-01",
        "from=2025-01-01&to=2025-06-01",
        "from=2025-02-01&to=2025-01-01",
        "from=01-01-2025&to=2025-01-31",
        f"{RANGE}&status=NOPE",
        f"{RANGE}&limit=0",
        f"{RANGE}&offset=x",
        f"{RANGE}&room_id=0",
    ],
)
def test_history_invalid_query_is_400(query):
    from src.domain.models.role_name import RoleName

    client = make_history_client(RoleName.MANAGER)
    assert client.get(f"/attendance/history?{query}", headers=AUTH).status_code == 400


def test_history_employee_gets_403_and_missing_token_401():
    from src.domain.models.role_name import RoleName

    client = make_history_client(RoleName.EMPLOYEE)
    assert client.get(f"/attendance/history?{RANGE}", headers=AUTH).status_code == 403
    assert client.get(f"/attendance/history?{RANGE}").status_code == 401
