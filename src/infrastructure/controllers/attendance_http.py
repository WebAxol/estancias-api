from typing import Any

from fastapi.responses import JSONResponse

from src.application.attendance.record.record_command import (
    AttendanceEntry,
    RecordAttendanceCommand,
)
from src.application.attendance.record.record_usecase import RecordAttendanceUseCase
from src.application.errors import InvalidCommandError
from src.domain.models.employee_attendance import AttendanceStatus, EmployeeAttendance
from src.domain.ports.token_issuer import TokenIssuer
from src.infrastructure.controllers.http_common import authenticate, respond, success


def _attendance_to_dict(attendance: EmployeeAttendance) -> dict[str, Any]:
    return {
        "id": attendance.id,
        "employee_id": attendance.employee_id,
        "status": attendance.status.value,
        "registered_by": attendance.registered_by,
        "registered_at": attendance.registered_at.isoformat(),
    }


def _parse_entries(body: dict[str, Any]) -> tuple[AttendanceEntry, ...]:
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
        entries.append(AttendanceEntry(employee_id=record.get("employee_id"), status=status))
    return tuple(entries)


class AttendanceController:
    def __init__(self, record: RecordAttendanceUseCase, tokens: TokenIssuer) -> None:
        self._record = record
        self._tokens = tokens

    def record(self, authorization: str | None, body: dict[str, Any]) -> JSONResponse:
        def action() -> JSONResponse:
            session = authenticate(self._tokens, authorization)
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
