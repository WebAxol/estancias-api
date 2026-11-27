from typing import Any

from fastapi.responses import JSONResponse

from src.application.attendance.list.list_command import ListAttendanceCommand
from src.application.attendance.list.list_usecase import (
    EmployeeAttendanceSummary,
    ListAttendanceUseCase,
)
from src.application.attendance.record.record_command import (
    AttendanceRecordItem,
    RecordAttendanceCommand,
)
from src.application.attendance.record.record_usecase import RecordAttendanceUseCase
from src.application.errors import InvalidCommandError
from src.domain.models.attendance_entry import AttendanceStatus, AttendanceEntry
from src.domain.ports.token_issuer import TokenIssuer
from src.infrastructure.controllers.employee_http import _employee_to_dict
from src.infrastructure.controllers.http_common import authenticate_session, respond, success


def _attendance_to_dict(attendance: AttendanceEntry) -> dict[str, Any]:
    return {
        "id": attendance.id,
        "employee_id": attendance.employee_id,
        "status": attendance.status.value,
        "registered_by": attendance.registered_by,
        "registered_at": attendance.registered_at.isoformat(),
    }


def _summary_to_dict(summary: EmployeeAttendanceSummary) -> dict[str, Any]:
    return {
        "employee": _employee_to_dict(summary.employee),
        "attendances": [_attendance_to_dict(a) for a in summary.attendances],
    }


def _parse_entries(body: dict[str, Any]) -> tuple[AttendanceRecordItem, ...]:
    records = body.get("records")
    if not isinstance(records, list):
        raise InvalidCommandError("records must be an array")
    entries = []
    for record in records:
        if not isinstance(record, dict):
            raise InvalidCommandError("records must contain objects")
        raw_status = record.get("status")
        try:
            status = AttendanceStatus(raw_status)
        except ValueError:
            raise InvalidCommandError("status must be ON_TIME, LATE or ABSENT") from None
        entries.append(AttendanceRecordItem(
                employee_id=record.get("employee_id"),
                status=status,
                reason=record.get("reason"),
            ))
    return tuple(entries)


class AttendanceController:
    def __init__(
        self,
        record: RecordAttendanceUseCase,
        list_attendance: ListAttendanceUseCase,
        tokens: TokenIssuer,
    ) -> None:
        self._record = record
        self._list = list_attendance
        self._tokens = tokens

    def record(self, authorization: str | None, body: dict[str, Any]) -> JSONResponse:
        def action() -> JSONResponse:
            session = authenticate_session(self._tokens, authorization)
            command = RecordAttendanceCommand(
                session=session, entries=_parse_entries(body)
            )
            attendances = self._record.execute(command)
            return success(
                "attendance recorded",
                {"attendances": [_attendance_to_dict(a) for a in attendances]},
                201,
            )

        return respond(action)

    def list(self, authorization: str | None) -> JSONResponse:
        def action() -> JSONResponse:
            session = authenticate_session(self._tokens, authorization)
            summaries = self._list.execute(ListAttendanceCommand(session=session))
            return success(
                "attendance listed",
                {"employees": [_summary_to_dict(s) for s in summaries]},
            )

        return respond(action)
