"""POST /sync end to end: real use cases and the in-memory repositories that enforce
the database uniqueness rules (R12)."""
from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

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
MONDAY = datetime(2024, 12, 30, 12, 0, tzinfo=timezone.utc)
TUESDAY = MONDAY + timedelta(days=1)


class StubTokens(FakeTokenIssuer):
    def __init__(self, session):
        super().__init__()
        self._session = session

    def verify(self, access_token):
        return self._session


class Harness:
    def __init__(self, role=RoleName.COORDINATOR, now=MONDAY):
        principal = make_principal(role, subsidiary_id=1, room_id=1)
        employees = FakeEmployeeRepository(
            make_employee(id=10, subsidiary_id=1, room_id=1),
            make_employee(id=11, email="b@x.com", subsidiary_id=1, room_id=1),
            make_employee(id=20, email="c@x.com", subsidiary_id=2, room_id=5),
        )
        self.clock = FakeClock(now)
        subsidiaries = FakeSubsidiaryRepository()
        self.attendances = FakeAttendanceRepository()
        controller = SyncController(
            RecordAttendanceUseCase(employees, subsidiaries, self.attendances, self.clock),
            ExitAttendanceUseCase(employees, subsidiaries, self.attendances, self.clock),
            AuthenticateUseCase(StubTokens(principal.session), FakeRevokedTokenCache(), employees, self.clock),
        )
        app = FastAPI()
        register_error_handlers(app)
        app.include_router(build_sync_router(controller))
        self.client = TestClient(app, raise_server_exceptions=False)

    def sync(self, items):
        res = self.client.post("/sync", headers=AUTH, json={"items": items})
        assert res.status_code == 200
        return res.json()["data"]["results"]


def record(employee_id, status, occurred_at, **fields):
    return {
        "employee_id": employee_id,
        "status": status,
        "occurred_at": occurred_at.isoformat(),
        "client_uuid": str(uuid4()),
        **fields,
    }
def test_one_workday_registered_offline_is_uploaded_in_two_batches():
    h = Harness(now=MONDAY + timedelta(hours=8))
    arrive = record(11, "ON_TIME", MONDAY - timedelta(hours=3))
    leave = record(11, "EXITED", MONDAY + timedelta(hours=5))
    first = h.sync([arrive])
    second = h.sync([leave])
    assert [r["status"] for r in first + second] == ["created", "created"]
    assert len(h.attendances.items) == 2
    assert {a.work_date for a in h.attendances.items} == {date(2024, 12, 30)}
    assert second[0]["data"]["attendance"]["status"] == "EXITED"
def test_replaying_the_same_body_returns_duplicates_and_stores_nothing_new():
    h = Harness()
    body = [
        record(10, "ON_TIME", MONDAY),
        record(11, "LATE", MONDAY),
        record(10, "EXITED", MONDAY),
    ]
    assert [r["status"] for r in h.sync(body)] == ["created"] * 3
    stored = len(h.attendances.items)
    assert [r["status"] for r in h.sync(body)] == ["duplicate"] * 3
    assert len(h.attendances.items) == stored
def test_unauthorized_item_is_rejected_without_stopping_the_others():
    h = Harness()
    results = h.sync(
        [
            record(11, "ON_TIME", MONDAY),
            record(20, "ON_TIME", MONDAY),  # other subsidiary
            record(10, "ON_TIME", MONDAY),
        ]
    )
    assert [r["status"] for r in results] == ["created", "rejected", "created"]
    assert results[1]["error"]["code"] == "FORBIDDEN"
    assert {a.employee_id for a in h.attendances.items} == {10, 11}
def test_occurred_at_out_of_window_is_rejected_and_the_rest_is_kept():
    h = Harness()
    results = h.sync(
        [
            record(10, "ON_TIME", MONDAY - timedelta(days=8)),
            record(10, "ON_TIME", MONDAY + timedelta(hours=1)),
            record(10, "ON_TIME", MONDAY),
        ]
    )
    assert [r["status"] for r in results] == ["rejected", "rejected", "created"]
    assert results[0]["error"]["code"] == "INVALID_REQUEST"
    assert results[1]["error"]["code"] == "INVALID_REQUEST"
    assert len(h.attendances.items) == 1
def test_monday_record_uploaded_on_tuesday_keeps_mondays_work_date():
    h = Harness(now=TUESDAY)
    results = h.sync([record(10, "ON_TIME", MONDAY)])
    assert results[0]["status"] == "created"
    assert h.attendances.items[0].work_date == date(2024, 12, 30)
    assert results[0]["data"]["attendance"]["work_date"] == "2024-12-30"
