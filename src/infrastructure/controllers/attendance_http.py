from datetime import date, datetime
from typing import Any
from uuid import UUID

from fastapi.responses import JSONResponse

from src.application.attendance.coverage.coverage_command import CoverageCommand
from src.application.attendance.coverage.coverage_usecase import CoverageUseCase
from src.application.attendance.history.history_command import AttendanceHistoryCommand
from src.application.attendance.history.history_usecase import AttendanceHistoryUseCase
from src.application.attendance.list.list_command import ListAttendanceCommand
from src.application.attendance.list.list_usecase import ListAttendanceUseCase
from src.application.attendance.batch_result import BatchResult
from src.application.attendance.exit.exit_command import ExitAttendanceCommand, ExitItem
from src.application.attendance.exit.exit_usecase import ExitAttendanceUseCase
from src.application.attendance.record.record_command import (
    AttendanceRecordItem,
    RecordAttendanceCommand,
)
from src.application.attendance.record.record_usecase import RecordAttendanceUseCase
from src.application.attendance.me.arrive.arrive_command import ArriveSelfCommand
from src.application.attendance.me.arrive.arrive_usecase import ArriveSelfUseCase
from src.application.attendance.me.exit.exit_command import ExitSelfCommand
from src.application.attendance.me.exit.exit_usecase import ExitSelfUseCase
from src.application.attendance.me.list.list_command import ListMyAttendanceCommand
from src.application.attendance.me.list.list_usecase import ListMyAttendanceUseCase
from src.application.errors import InvalidCommandError
from src.application.session.authenticate.authenticate_usecase import AuthenticateUseCase
from src.domain.models.attendance_entry import AttendanceStatus, AttendanceEntry
from src.domain.ports.token_issuer import TokenIssuer
from src.domain.models.attendance_view import AttendanceView, RoomSheet
from src.domain.models.coverage import SiteCoverage
from src.infrastructure.controllers.employee_http import (
    _parse_int_with_default,
    _parse_optional_int,
    _view_to_dict,
)
from src.infrastructure.controllers.http_common import authenticate, authenticate_session, respond, success


def _attendance_to_dict(attendance: AttendanceEntry) -> dict[str, Any]:
    return {
        "id": attendance.id,
        "employee_id": attendance.employee_id,
        "status": attendance.status.value,
        "registered_by": attendance.registered_by,
        "registered_at": attendance.registered_at.isoformat(),
        "occurred_at": attendance.occurred_at.isoformat(),
        "work_date": attendance.work_date.isoformat(),
        "reason": attendance.reason,
        "client_uuid": None if attendance.client_uuid is None else str(attendance.client_uuid),
    }


def _parse_required_date(raw: str | None, name: str) -> date:
    if raw is None:
        raise InvalidCommandError(f"{name} is required")
    try:
        return date.fromisoformat(raw)
    except ValueError:
        raise InvalidCommandError(f"{name} must be YYYY-MM-DD") from None


def _parse_status(raw: str | None) -> AttendanceStatus | None:
    if raw is None:
        return None
    try:
        return AttendanceStatus(raw)
    except ValueError:
        raise InvalidCommandError(
            "status must be ON_TIME, LATE, ABSENT or EXITED"
        ) from None


def _history_to_dict(view: AttendanceView) -> dict[str, Any]:
    data = _attendance_to_dict(view.entry)
    data.update(
        employee_name=view.employee_name,
        room_id=view.entry.room_id,
        schedule_id=view.entry.schedule_id,
        registered_by_name=view.registered_by_name,
    )
    return data


def _parse_occurred_at(raw: Any) -> datetime | None:
    if raw is None:
        return None
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        raise InvalidCommandError("occurred_at must be an ISO 8601 date and time") from None


def _parse_client_uuid(raw: Any) -> UUID | None:
    if raw is None:
        return None
    try:
        return UUID(raw)
    except (AttributeError, ValueError, TypeError):
        raise InvalidCommandError("client_uuid must be a UUID") from None


def _parse_date(raw: str | None) -> date | None:
    if raw is None:
        return None
    try:
        return date.fromisoformat(raw)
    except ValueError:
        raise InvalidCommandError("date must be YYYY-MM-DD") from None


def _sheet_to_dict(sheet: RoomSheet) -> dict[str, Any]:
    c = sheet.coverage
    return {
        "room_id": sheet.room.id,
        "subsidiary_id": sheet.room.subsidiary_id,
        "name": sheet.room.name,
        "date": sheet.work_date.isoformat(),
        "coverage": {
            "required": c.required,
            "assigned": c.assigned,
            "absent": c.absent,
            "present": c.present,
            "available": c.available,
            "below_minimum": c.below_minimum,
        },
        "employees": [
            {
                "employee": _view_to_dict(row.employee),
                "attendances": [_attendance_to_dict(a) for a in row.attendances],
            }
            for row in sheet.employees
        ],
    }


def _site_coverage_to_dict(site: SiteCoverage) -> dict[str, Any]:
    return {
        "subsidiary_id": site.subsidiary_id,
        "name": site.name,
        "date": None if site.work_date is None else site.work_date.isoformat(),
        "required": site.required,
        "assigned": site.assigned,
        "absent": site.absent,
        "present": site.present,
        "rooms_below_minimum": site.rooms_below_minimum,
        "complete": site.complete,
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
                occurred_at=_parse_occurred_at(record.get("occurred_at")),
                client_uuid=_parse_client_uuid(record.get("client_uuid")),
            ))
    return tuple(entries)


def _parse_exit_items(body: dict[str, Any]) -> tuple[ExitItem, ...]:
    ids = body.get("employee_ids")
    if not isinstance(ids, list):
        raise InvalidCommandError("employee_ids must be an array")
    uuids = body.get("client_uuids")
    if uuids is None:
        uuids = [None] * len(ids)
    if not isinstance(uuids, list) or len(uuids) != len(ids):
        raise InvalidCommandError("client_uuids must be an array as long as employee_ids")
    return tuple(ExitItem(i, _parse_client_uuid(u)) for i, u in zip(ids, uuids))


def _batch_response(message: str, result: BatchResult) -> JSONResponse:
    data = {
        "attendances": [_attendance_to_dict(a) for a in result.entries],
        "duplicates": sorted(result.duplicates),
    }
    if result.created:
        return success(message, data, 201)
    return success(f"{message} (all duplicates)", data)


class AttendanceController:
    def __init__(
        self,
        record: RecordAttendanceUseCase,
        list_attendance: ListAttendanceUseCase,
        tokens: TokenIssuer,
        arrive_self: ArriveSelfUseCase,
        exit_self: ExitSelfUseCase,
        list_mine: ListMyAttendanceUseCase,
        authenticator: AuthenticateUseCase,
        exit_group: ExitAttendanceUseCase,
        history: AttendanceHistoryUseCase | None = None,
        coverage: CoverageUseCase | None = None,
    ) -> None:
        self._record = record
        self._list = list_attendance
        self._tokens = tokens
        self._arrive_self = arrive_self
        self._exit_self = exit_self
        self._list_mine = list_mine
        self._authenticator = authenticator
        self._exit_group = exit_group
        self._history = history
        self._coverage = coverage

    def record(self, authorization: str | None, body: dict[str, Any]) -> JSONResponse:
        def action() -> JSONResponse:
            principal = authenticate(self._authenticator, authorization)
            result = self._record.execute(
                RecordAttendanceCommand(principal=principal, entries=_parse_entries(body))
            )
            return _batch_response("attendance recorded", result)

        return respond(action)

    def exit_group(self, authorization: str | None, body: dict[str, Any]) -> JSONResponse:
        def action() -> JSONResponse:
            principal = authenticate(self._authenticator, authorization)
            result = self._exit_group.execute(
                ExitAttendanceCommand(
                    principal=principal,
                    items=_parse_exit_items(body),
                    occurred_at=_parse_occurred_at(body.get("occurred_at")),
                )
            )
            return _batch_response("exit recorded", result)

        return respond(action)

    def list(
        self,
        authorization: str | None,
        day: str | None,
        subsidiary_id: str | None,
        room_id: str | None,
    ) -> JSONResponse:
        def action() -> JSONResponse:
            principal = authenticate(self._authenticator, authorization)
            sheets = self._list.execute(
                ListAttendanceCommand(
                    principal=principal,
                    date=_parse_date(day),
                    subsidiary_id=_parse_optional_int(subsidiary_id),
                    room_id=_parse_optional_int(room_id),
                )
            )
            return success(
                "attendance listed", {"rooms": [_sheet_to_dict(s) for s in sheets]}
            )

        return respond(action)

    def history(
        self,
        authorization: str | None,
        date_from: str | None,
        date_to: str | None,
        employee_id: str | None,
        status: str | None,
        room_id: str | None,
        subsidiary_id: str | None,
        limit: str | None,
        offset: str | None,
    ) -> JSONResponse:
        def action() -> JSONResponse:
            principal = authenticate(self._authenticator, authorization)
            result = self._history.execute(
                AttendanceHistoryCommand(
                    principal=principal,
                    date_from=_parse_required_date(date_from, "from"),
                    date_to=_parse_required_date(date_to, "to"),
                    employee_id=_parse_optional_int(employee_id),
                    status=_parse_status(status),
                    room_id=_parse_optional_int(room_id),
                    subsidiary_id=_parse_optional_int(subsidiary_id),
                    limit=_parse_int_with_default(limit, 200),
                    offset=_parse_int_with_default(offset, 0),
                )
            )
            return success(
                "attendance history listed",
                {
                    "attendances": [_history_to_dict(v) for v in result.items],
                    "total": result.total,
                },
            )

        return respond(action)

    def coverage(
        self,
        authorization: str | None,
        day: str | None,
        subsidiary_id: str | None,
    ) -> JSONResponse:
        def action() -> JSONResponse:
            principal = authenticate(self._authenticator, authorization)
            sites = self._coverage.execute(
                CoverageCommand(
                    principal=principal,
                    date=_parse_date(day),
                    subsidiary_id=_parse_optional_int(subsidiary_id),
                )
            )
            return success(
                "coverage listed",
                {"sites": [_site_coverage_to_dict(s) for s in sites]},
            )

        return respond(action)

    def arrive_self(self, authorization: str | None, body: dict[str, Any]) -> JSONResponse:
        def action() -> JSONResponse:
            principal = authenticate(self._authenticator, authorization)
            result = self._arrive_self.execute(
                ArriveSelfCommand(
                    principal=principal,
                    occurred_at=_parse_occurred_at(body.get("occurred_at")),
                    client_uuid=_parse_client_uuid(body.get("client_uuid")),
                )
            )
            data = {
                "attendance": _attendance_to_dict(result.entry),
                "schedule_missing": result.schedule_missing,
            }
            if result.duplicate:
                return success("arrival already recorded", data)
            return success("arrival recorded", data, 201)

        return respond(action)

    def exit_self(self, authorization: str | None, body: dict[str, Any]) -> JSONResponse:
        def action() -> JSONResponse:
            principal = authenticate(self._authenticator, authorization)
            result = self._exit_self.execute(
                ExitSelfCommand(
                    principal=principal,
                    occurred_at=_parse_occurred_at(body.get("occurred_at")),
                    client_uuid=_parse_client_uuid(body.get("client_uuid")),
                )
            )
            data = {"attendance": _attendance_to_dict(result.entry)}
            if result.duplicate:
                return success("exit already recorded", data)
            return success("exit recorded", data, 201)

        return respond(action)

    def list_self(self, authorization: str | None, day: str | None) -> JSONResponse:
        def action() -> JSONResponse:
            principal = authenticate(self._authenticator, authorization)
            entries = self._list_mine.execute(
                ListMyAttendanceCommand(principal=principal, date=_parse_date(day))
            )
            return success(
                "attendance listed", {"attendances": [_attendance_to_dict(a) for a in entries]}
            )

        return respond(action)
