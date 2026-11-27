"""POST /sync, wired with fakes (no database)."""
from datetime import timedelta
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.application.attendance.exit.exit_usecase import ExitAttendanceUseCase
from src.application.attendance.me.arrive.arrive_usecase import ArriveSelfUseCase
from src.application.attendance.me.exit.exit_usecase import ExitSelfUseCase
from src.application.attendance.record.record_usecase import RecordAttendanceUseCase
from src.application.incident.record.record_usecase import RecordIncidentUseCase
from src.application.session.authenticate.authenticate_usecase import AuthenticateUseCase
from src.domain.models.incident_type import IncidentType
from src.domain.models.role_name import RoleName
from src.infrastructure.controllers.http_errors import register_error_handlers
from src.infrastructure.controllers.sync_http import SyncController
from src.infrastructure.routes.sync import build_sync_router
from tests.fakes import (
    NOW,
    FakeAttendanceRepository,
    FakeClock,
    FakeEmployeeRepository,
    FakeIncidentRepository,
    FakeIncidentTypeRepository,
    FakeRevokedTokenCache,
    FakeScheduleRepository,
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
        ArriveSelfUseCase(employees, subsidiaries, FakeScheduleRepository(), attendances, clock),
        ExitSelfUseCase(employees, subsidiaries, attendances, clock),
        ExitAttendanceUseCase(employees, subsidiaries, attendances, clock),
        RecordIncidentUseCase(
            employees,
            FakeIncidentTypeRepository(IncidentType(name="Late", id=2)),
            FakeIncidentRepository(),
            clock,
        ),
        AuthenticateUseCase(tokens, FakeRevokedTokenCache(), employees, clock),
        max_items=max_items,
    )
    app = FastAPI()
    register_error_handlers(app)
    app.include_router(build_sync_router(controller))
    return TestClient(app, raise_server_exceptions=False)


def item(kind, **fields):
    return {"type": kind, "client_uuid": str(uuid4()), **fields}


def statuses(response):
    return [r["status"] for r in response.json()["data"]["results"]]


def test_mixed_batch_returns_one_result_per_item_and_isolates_failures():
    items = [
        item("attendance_self", occurred_at=NOW.isoformat()),
        item("attendance", employee_id=11, status="ON_TIME"),
        item("attendance", employee_id=20, status="ON_TIME"),  # other site
        item("incident", incident_type_id=2, employee_ids=[11]),
        item("attendance_exit", occurred_at=NOW.isoformat()),
        item("attendance_exit", employee_id=11),
        item("incident", incident_type_id=99, employee_ids=[11]),
    ]
    res = make_client().post("/sync", headers=AUTH, json={"items": items})
    assert res.status_code == 200
    results = res.json()["data"]["results"]
    assert [r["index"] for r in results] == list(range(7))
    assert [r["client_uuid"] for r in results] == [i["client_uuid"] for i in items]
    assert [r["status"] for r in results] == [
        "created", "created", "rejected", "created", "created", "created", "rejected",
    ]
    assert results[2]["error"]["code"] == "FORBIDDEN"
    assert results[6]["error"]["code"] == "NOT_FOUND"
    assert results[0]["data"]["attendance"]["status"] == "ON_TIME"
    assert results[3]["data"]["incident"]["employee_ids"] == [11]


def test_replaying_the_same_body_gives_duplicates():
    client = make_client()
    body = {
        "items": [
            item("attendance_self"),
            item("attendance", employee_id=11, status="LATE"),
            item("incident", incident_type_id=2, employee_ids=[11]),
        ]
    }
    assert statuses(client.post("/sync", headers=AUTH, json=body)) == ["created"] * 3
    assert statuses(client.post("/sync", headers=AUTH, json=body)) == ["duplicate"] * 3


def test_item_rules_are_the_single_endpoint_rules():
    items = [
        item("attendance_self", occurred_at=(NOW - timedelta(days=8)).isoformat()),
        item("attendance_self", occurred_at="yesterday"),
        item("attendance", employee_id=11, status="ABSENT"),  # reason required
        item("attendance_exit"),  # no arrival
    ]
    res = make_client().post("/sync", headers=AUTH, json={"items": items})
    assert res.status_code == 200
    results = res.json()["data"]["results"]
    assert statuses(res) == ["rejected"] * 4
    assert [r["error"]["code"] for r in results] == [
        "INVALID_REQUEST", "INVALID_REQUEST", "INVALID_REQUEST", "CONFLICT",
    ]


def test_employee_items_are_forbidden_individually():
    items = [item("attendance", employee_id=11, status="ON_TIME"), item("attendance_self")]
    res = make_client(RoleName.EMPLOYEE).post("/sync", headers=AUTH, json={"items": items})
    assert res.status_code == 200
    assert statuses(res) == ["rejected", "created"]
    assert res.json()["data"]["results"][0]["error"]["code"] == "FORBIDDEN"


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"items": []},
        {"items": "x"},
        {"items": ["x"]},
        {"items": [{"client_uuid": str(uuid4())}]},
        {"items": [{"type": "nope", "client_uuid": str(uuid4())}]},
        {"items": [{"type": "attendance_self"}]},
    ],
)
def test_invalid_envelope_is_400(body):
    res = make_client().post("/sync", headers=AUTH, json=body)
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "INVALID_REQUEST"


def test_more_than_the_limit_is_400_and_the_limit_is_accepted():
    client = make_client(max_items=2)
    ok = [item("attendance_self"), item("attendance_self")]
    assert client.post("/sync", headers=AUTH, json={"items": ok}).status_code == 200
    too_many = ok + [item("attendance_self")]
    assert client.post("/sync", headers=AUTH, json={"items": too_many}).status_code == 400


def test_requires_authentication():
    res = make_client().post("/sync", json={"items": [item("attendance_self")]})
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "UNAUTHENTICATED"
