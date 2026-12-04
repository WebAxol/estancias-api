"""POST /sync, wired with fakes (no database)."""
from datetime import timedelta
from uuid import uuid4
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from src.application.attendance.exit.exit_usecase import ExitAttendanceUseCase
from src.application.attendance.record.record_usecase import RecordAttendanceUseCase
from src.application.session.authenticate.authenticate_usecase import AuthenticateUseCase
from src.domain.models.role_name import RoleName
from src.infrastructure.controllers.http_errors import register_error_handlers
from src.infrastructure.controllers.sync_http import SyncController
from src.infrastructure.routes.sync import build_sync_router
from tests.fakes import (
    NOW,
    FakeAttendanceRepository,
    FakeClock,
    FakeEmployeeRepository,
    FakeRevokedTokenCache,
    FakeSubsidiaryRepository,
    FakeTokenIssuer,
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
def make_client(role=RoleName.COORDINATOR, max_items=500):
    principal = make_principal(role, subsidiary_id=1, room_id=1)
    employees = FakeEmployeeRepository(
        make_employee(id=10, subsidiary_id=1, room_id=1),
        make_employee(id=11, email="b@x.com", subsidiary_id=1, room_id=1),
        make_employee(id=20, email="c@x.com", subsidiary_id=2, room_id=5),
    )
    clock, subsidiaries = FakeClock(), FakeSubsidiaryRepository()
    attendances = FakeAttendanceRepository()
    tokens = StubTokens(principal.session)
    controller = SyncController(
        RecordAttendanceUseCase(employees, subsidiaries, attendances, clock),
        ExitAttendanceUseCase(employees, subsidiaries, attendances, clock),
        AuthenticateUseCase(tokens, FakeRevokedTokenCache(), employees, clock),
        max_items=max_items,
    )
    app = FastAPI()
    register_error_handlers(app)
    app.include_router(build_sync_router(controller))
    return TestClient(app, raise_server_exceptions=False)
def record(employee_id, status="ON_TIME", occurred_at=None, **fields):
    return {
        "employee_id": employee_id,
        "status": status,
        "occurred_at": occurred_at or NOW.isoformat(),
        "client_uuid": str(uuid4()),
        **fields,
    }
def statuses(response):
    return [r["status"] for r in response.json()["data"]["results"]]
def test_mixed_batch_returns_one_result_per_item_and_isolates_failures():
    items = [
        record(10),
        record(11, "ABSENT", reason="Sick"),
        record(20),  # other site
        record(10, "EXITED"),
        record(11, "EXITED"),  # absent, so no arrival
    ]
    res = make_client().post("/sync", headers=AUTH, json={"items": items})
    assert res.status_code == 200
    results = res.json()["data"]["results"]
    assert [r["index"] for r in results] == list(range(5))
    assert [r["client_uuid"] for r in results] == [i["client_uuid"] for i in items]
    assert [r["status"] for r in results] == [
        "created", "created", "rejected", "created", "rejected",
    ]
    assert results[2]["error"]["code"] == "FORBIDDEN"
    assert results[4]["error"]["code"] == "CONFLICT"
    assert results[0]["data"]["attendance"]["status"] == "ON_TIME"
    assert results[3]["data"]["attendance"]["status"] == "EXITED"
def test_a_record_as_the_api_returns_it_is_accepted():
    full = {
        "id": 5,
        "employee_id": 11,
        "status": "ON_TIME",
        "registered_by": 10,
        "registered_at": NOW.isoformat(),
        "occurred_at": NOW.isoformat(),
        "work_date": NOW.date().isoformat(),
        "reason": None,
        "client_uuid": str(uuid4()),
    }
    res = make_client().post("/sync", headers=AUTH, json={"items": [full]})
    assert statuses(res) == ["created"]
def test_replaying_the_same_body_gives_duplicates():
    client = make_client()
    body = {"items": [record(10, "LATE"), record(11), record(10, "EXITED")]}
    assert statuses(client.post("/sync", headers=AUTH, json=body)) == ["created"] * 3
    assert statuses(client.post("/sync", headers=AUTH, json=body)) == ["duplicate"] * 3
def test_item_rules_are_the_single_endpoint_rules():
    items = [
        record(10, occurred_at=(NOW - timedelta(days=8)).isoformat()),
        record(10, occurred_at="yesterday"),
        record(11, "ABSENT"),  # reason required
        record(11, "EXITED"),  # no arrival
        record(10, "UNKNOWN"),
        {**record(10), "occurred_at": None},
        record("x"),
    ]
    res = make_client().post("/sync", headers=AUTH, json={"items": items})
    assert res.status_code == 200
    results = res.json()["data"]["results"]
    assert statuses(res) == ["rejected"] * 7
    assert [r["error"]["code"] for r in results] == [
        "INVALID_REQUEST", "INVALID_REQUEST", "INVALID_REQUEST", "CONFLICT",
        "INVALID_REQUEST", "INVALID_REQUEST", "INVALID_REQUEST",
    ]
def test_employee_items_are_forbidden_individually():
    items = [record(11), record(10, "EXITED")]
    res = make_client(RoleName.EMPLOYEE).post("/sync", headers=AUTH, json={"items": items})
    assert res.status_code == 200
    assert statuses(res) == ["rejected", "rejected"]
    assert [r["error"]["code"] for r in res.json()["data"]["results"]] == ["FORBIDDEN"] * 2
@pytest.mark.parametrize(
    "body",
    [
        {},
        {"items": []},
        {"items": "x"},
        {"items": ["x"]},
        {"items": [{"employee_id": 10, "status": "ON_TIME"}]},
    ],
)
def test_invalid_envelope_is_400(body):
    res = make_client().post("/sync", headers=AUTH, json=body)
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "INVALID_REQUEST"
def test_more_than_the_limit_is_400_and_the_limit_is_accepted():
    client = make_client(max_items=2)
    ok = [record(10), record(11)]
    assert client.post("/sync", headers=AUTH, json={"items": ok}).status_code == 200
    too_many = [record(10), record(11), record(10, "EXITED")]
    assert client.post("/sync", headers=AUTH, json={"items": too_many}).status_code == 400
def test_requires_authentication():
    res = make_client().post("/sync", json={"items": [record(10)]})
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "UNAUTHENTICATED"
