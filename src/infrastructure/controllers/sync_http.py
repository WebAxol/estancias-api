"""`POST /sync`: uploads attendance records made offline, one independent result per item (R12).
Every item is an attendance record as the API returns it. `EXITED` goes through the
group exit use case and any other status through the group record use case, so
permission and scope rules are the ones of `POST /attendance` and `POST /attendance/exit`.
Each use case call is its own transaction, so a rejected item does not undo the others.
"""
from typing import Any
from fastapi.responses import JSONResponse
from src.application.attendance.exit.exit_command import ExitAttendanceCommand, ExitItem
from src.application.attendance.exit.exit_usecase import ExitAttendanceUseCase
from src.application.attendance.record.record_command import RecordAttendanceCommand
from src.application.attendance.record.record_usecase import RecordAttendanceUseCase
from src.application.errors import InvalidCommandError
from src.application.session.authenticate.authenticate_usecase import AuthenticateUseCase
from src.domain.models.attendance_entry import AttendanceStatus
from src.domain.models.principal import Principal
from src.infrastructure.controllers.attendance_http import (
    _attendance_to_dict,
    _parse_client_uuid,
    _parse_entries,
    _parse_occurred_at,
)
from src.infrastructure.controllers.http_common import authenticate, map_error, respond, success
DEFAULT_MAX_ITEMS = 500
class SyncController:
    def __init__(
        self,
        record: RecordAttendanceUseCase,
        exit_group: ExitAttendanceUseCase,
        authenticator: AuthenticateUseCase,
        max_items: int = DEFAULT_MAX_ITEMS,
    ) -> None:
        self._record = record
        self._exit_group = exit_group
        self._authenticator = authenticator
        self._max_items = max_items
    def sync(self, authorization: str | None, body: dict[str, Any]) -> JSONResponse:
        def action() -> JSONResponse:
            principal = authenticate(self._authenticator, authorization)
            items = self._validate_envelope(body)
            results = [self._process(i, principal, item) for i, item in enumerate(items)]
            return success("sync processed", {"results": results})
        return respond(action)
    def _validate_envelope(self, body: dict[str, Any]) -> list[dict[str, Any]]:
        items = body.get("items") if isinstance(body, dict) else None
        if not isinstance(items, list) or not items:
            raise InvalidCommandError("items must be a non-empty array")
        if len(items) > self._max_items:
            raise InvalidCommandError(f"items must have at most {self._max_items} elements")
        for position, item in enumerate(items):
            if not isinstance(item, dict):
                raise InvalidCommandError(f"items[{position}] must be an object")
            if item.get("client_uuid") is None:
                raise InvalidCommandError(f"items[{position}].client_uuid is required")
        return items
    def _process(self, index: int, principal: Principal, item: dict[str, Any]) -> dict[str, Any]:
        result: dict[str, Any] = {"index": index, "client_uuid": item["client_uuid"]}
        try:
            duplicate, data = self._execute(principal, item)
        except Exception as exc:
            message, code, _ = map_error(exc)
            return {**result, "status": "rejected", "error": {"code": code, "message": message}}
        return {**result, "status": "duplicate" if duplicate else "created", "data": data}
    def _execute(self, principal: Principal, item: dict[str, Any]) -> tuple[bool, dict[str, Any]]:
        client_uuid = _parse_client_uuid(item.get("client_uuid"))
        occurred_at = _parse_occurred_at(item.get("occurred_at"))
        if occurred_at is None:
            raise InvalidCommandError("occurred_at is required")
        if item.get("status") == AttendanceStatus.EXITED.value:
            batch = self._exit_group.execute(
                ExitAttendanceCommand(
                    principal=principal,
                    items=(ExitItem(item.get("employee_id"), client_uuid),),
                    occurred_at=occurred_at,
                )
            )
        else:
            batch = self._record.execute(
                RecordAttendanceCommand(principal=principal, entries=_parse_entries({"records": [item]}))
            )
        entry = batch.entries[0]
        return entry.employee_id in batch.duplicates, {"attendance": _attendance_to_dict(entry)}
