"""Report route, served by a minimal app wired with in-memory fakes."""
import csv
import io
from datetime import date, datetime, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.application.report.absences.absences_usecase import AbsencesReportUseCase
from src.application.report.attendance.attendance_usecase import AttendanceReportUseCase
from src.application.report.general.general_usecase import GeneralReportUseCase
from src.application.report.incidents.incidents_usecase import IncidentsReportUseCase
from src.application.report.personnel_changes.personnel_changes_usecase import (
    PersonnelChangesReportUseCase,
)
from src.application.report.turnover.turnover_usecase import TurnoverReportUseCase
from src.application.session.authenticate.authenticate_usecase import AuthenticateUseCase
from src.domain.errors import InvalidTokenError
from src.domain.models.report import (
    AbsenceReportRow,
    AttendanceReportRow,
    DailyReportRow,
    IncidentReportRow,
    PersonnelChangeReportRow,
    TurnoverCounts,
)
from src.domain.models.role_name import RoleName
from src.infrastructure.controllers.http_errors import register_error_handlers
from src.infrastructure.controllers.report_http import ReportController
from src.infrastructure.routes.report import build_report_router
from tests.fakes import (
    FakeClock,
    FakeEmployeeRepository,
    FakeReportQuery,
    FakeRevokedTokenCache,
    FakeSubsidiaryRepository,
    FakeTokenIssuer,
    make_employee,
    make_principal,
)

AUTH = {"Authorization": "Bearer valid"}
WHEN = datetime(2025, 1, 6, 8, 0, tzinfo=timezone.utc)
RANGE = "from=2025-01-01&to=2025-01-31"


class StubTokens(FakeTokenIssuer):
    def __init__(self, session):
        super().__init__()
        self._session = session

    def verify(self, access_token: str):
        if access_token != "valid":
            raise InvalidTokenError("invalid token")
        return self._session


def attendance_row(name="=cmd|' /C calc'!A0"):
    return AttendanceReportRow(
        work_date=date(2025, 1, 6), occurred_at=WHEN, status="LATE", reason="traffic, rain",
        employee_id=10, employee_name=name, subsidiary_id=1, subsidiary_name="S1",
        room_id=None, room_name=None,
    )


def make_client(role=RoleName.MANAGER):
    principal = make_principal(role)
    query = FakeReportQuery(
        turnover=[TurnoverCounts(1, "S1", date(2025, 1, 1), 1, 2, 3, 10, 8)],
        attendance=[attendance_row()],
        absences=[AbsenceReportRow(date(2025, 1, 7), "sick", 10, "Ana", 1, "S1", 1, "R1")],
        incidents=[IncidentReportRow(1, WHEN, 1, "S1", "Late", None, 10, "Ana", "Bo")],
        daily_counts=[DailyReportRow(date(2025, 1, 2), 4, 1, 2, 0)],
        personnel_changes=[
            PersonnelChangeReportRow(
                1, date(2025, 1, 2), "HIRED", 10, "Ana", None, None, 1, "S1",
                None, "Employee", "Bo", WHEN,
            )
        ],
    )
    subsidiaries = FakeSubsidiaryRepository()
    auth = AuthenticateUseCase(
        StubTokens(principal.session),
        FakeRevokedTokenCache(),
        FakeEmployeeRepository(make_employee(id=10, role_id=3)),
        FakeClock(),
    )
    controller = ReportController(
        TurnoverReportUseCase(query, subsidiaries, FakeClock()),
        AttendanceReportUseCase(query, subsidiaries),
        AbsencesReportUseCase(query, subsidiaries),
        IncidentsReportUseCase(query, subsidiaries),
        PersonnelChangesReportUseCase(query, subsidiaries),
        GeneralReportUseCase(query, subsidiaries),
        auth,
    )
    app = FastAPI()
    register_error_handlers(app)
    app.include_router(build_report_router(controller))
    return TestClient(app, raise_server_exceptions=False), query


def test_csv_headers_and_body():
    client, _ = make_client()
    res = client.get(f"/report/attendance?format=csv&{RANGE}", headers=AUTH)
    assert res.status_code == 200
    assert res.headers["content-type"] == "text/csv; charset=utf-8"
    assert res.headers["content-disposition"] == (
        'attachment; filename="attendance_2025-01-01_2025-01-31.csv"'
    )
    assert res.content.startswith(b"\xef\xbb\xbf")
    assert b"\r\n" in res.content and b"\n" not in res.content.replace(b"\r\n", b"")


def test_csv_quotes_and_injection_guard():
    client, _ = make_client()
    res = client.get(f"/report/attendance?format=csv&{RANGE}", headers=AUTH)
    rows = list(csv.reader(io.StringIO(res.content.decode("utf-8-sig"), newline="")))
    assert rows[0][0] == "work_date" and len(rows) == 2
    data = dict(zip(rows[0], rows[1]))
    assert data["employee_name"] == "'=cmd|' /C calc'!A0"
    assert data["reason"] == "traffic, rain"
    assert data["occurred_at"] == WHEN.isoformat() and data["room_id"] == ""
    assert '"traffic, rain"' in res.content.decode("utf-8")


@pytest.mark.parametrize("kind", ["turnover", "absences", "incidents", "personnel-changes"])
def test_every_kind_exports_csv(kind):
    client, _ = make_client()
    res = client.get(f"/report/{kind}?format=csv&{RANGE}", headers=AUTH)
    assert res.status_code == 200
    assert len(list(csv.reader(io.StringIO(res.text.lstrip("\ufeff"))))) == 2


def test_turnover_csv_has_rate_and_default_filename():
    client, _ = make_client()
    res = client.get("/report/turnover?format=csv", headers=AUTH)
    assert res.headers["content-disposition"] == 'attachment; filename="turnover.csv"'
    assert res.text.lstrip("\ufeff").splitlines()[1].endswith(",0.2222222222222222")


def test_json_envelope_without_format():
    client, query = make_client()
    res = client.get(f"/report/absences?{RANGE}", headers=AUTH)
    assert res.status_code == 200
    body = res.json()
    assert body["success"] is True
    assert body["data"]["rows"][0]["work_date"] == "2025-01-07"
    assert query.calls[0][2:] == (date(2025, 1, 1), date(2025, 1, 31))


def test_json_keeps_raw_text_without_guard():
    client, _ = make_client()
    row = client.get(f"/report/attendance?{RANGE}", headers=AUTH).json()["data"]["rows"][0]
    assert row["employee_name"].startswith("=")


@pytest.mark.parametrize("path, status, code", [
    ("/report/attendance?format=csv", 400, "INVALID_REQUEST"),
    (f"/report/attendance?format=csv&from=2025-01-01&to=2025-06-01", 400, "INVALID_REQUEST"),
    (f"/report/attendance?format=xml&{RANGE}", 400, "INVALID_REQUEST"),
    (f"/report/attendance?format=csv&{RANGE}&subsidiary_id=2", 403, "FORBIDDEN"),
    (f"/report/nothing?{RANGE}", 404, "NOT_FOUND"),
])
def test_errors_come_as_json_before_streaming(path, status, code):
    client, _ = make_client()
    res = client.get(path, headers=AUTH)
    assert res.status_code == status
    assert res.headers["content-type"].startswith("application/json")
    assert res.json()["error"]["code"] == code


@pytest.mark.parametrize("role", [RoleName.COORDINATOR, RoleName.EMPLOYEE])
@pytest.mark.parametrize("kind", ["attendance", "turnover"])
def test_coordinator_and_employee_get_403(role, kind):
    client, query = make_client(role)
    res = client.get(f"/report/{kind}?format=csv&{RANGE}", headers=AUTH)
    assert res.status_code == 403 and res.json()["error"]["code"] == "FORBIDDEN"
    assert query.calls == []


def test_requires_a_token_and_declares_permission():
    client, _ = make_client()
    assert client.get(f"/report/attendance?{RANGE}").status_code == 401
    spec = client.app.openapi()
    assert spec["paths"]["/report/{kind}"]["get"]["x-permission"] == "read.report.*"


def test_general_report_returns_every_day_with_zero_fill():
    client, _ = make_client()
    res = client.get("/report?from=2025-01-01&to=2025-01-03", headers=AUTH)
    assert res.status_code == 200
    assert res.json()["data"]["days"] == [
        {"date": "2025-01-01", "present": 0, "absences": 0, "additions": 0, "departures": 0},
        {"date": "2025-01-02", "present": 4, "absences": 1, "additions": 2, "departures": 0},
        {"date": "2025-01-03", "present": 0, "absences": 0, "additions": 0, "departures": 0},
    ]
    assert res.json()["data"]["total"] == {
        "present": 4, "absences": 1, "additions": 2, "departures": 0,
    }


def test_general_report_errors():
    client, _ = make_client()
    assert client.get("/report?from=2025-01-01&to=2025-01-03").status_code == 401
    assert client.get("/report?from=2025-01-01", headers=AUTH).status_code == 400
    assert client.get("/report?from=2025-01-05&to=2025-01-03", headers=AUTH).status_code == 400
    assert client.get(f"/report?{RANGE}&subsidiary_id=2", headers=AUTH).status_code == 403
    denied, _ = make_client(RoleName.COORDINATOR)
    assert denied.get(f"/report?{RANGE}", headers=AUTH).status_code == 403
