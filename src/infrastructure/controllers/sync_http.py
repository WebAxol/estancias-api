"""`POST /sync`: uploads records made offline, one independent result per item (R12).

The controller builds the command of each single-record use case, so permission
and scope rules are the ones of the single endpoints. Each use case call is its
own transaction, so a rejected item does not undo the others.
"""
from typing import Any

from fastapi.responses import JSONResponse

from src.application.attendance.exit.exit_command import ExitAttendanceCommand, ExitItem
from src.application.attendance.exit.exit_usecase import ExitAttendanceUseCase
from src.application.attendance.me.arrive.arrive_command import ArriveSelfCommand
from src.application.attendance.me.arrive.arrive_usecase import ArriveSelfUseCase
from src.application.attendance.me.exit.exit_command import ExitSelfCommand
from src.application.attendance.me.exit.exit_usecase import ExitSelfUseCase
from src.application.attendance.record.record_command import RecordAttendanceCommand
from src.application.attendance.record.record_usecase import RecordAttendanceUseCase
from src.application.errors import InvalidCommandError
from src.application.incident.record.record_command import RecordIncidentCommand
from src.application.incident.record.record_usecase import RecordIncidentUseCase
from src.application.session.authenticate.authenticate_usecase import AuthenticateUseCase
from src.domain.models.principal import Principal
from src.infrastructure.controllers.attendance_http import (
    _attendance_to_dict,
    _parse_client_uuid,
    _parse_entries,
    _parse_occurred_at,
)
from src.infrastructure.controllers.http_common import authenticate, map_error, respond, success
from src.infrastructure.controllers.incident_http import _incident_to_dict

ITEM_TYPES = ("attendance", "attendance_self", "attendance_exit", "incident")
DEFAULT_MAX_ITEMS = 500


class SyncController:
    def __init__(
        self,
        record: RecordAttendanceUseCase,
        arrive_self: ArriveSelfUseCase,
        exit_self: ExitSelfUseCase,
        exit_group: ExitAttendanceUseCase,
        record_incident: RecordIncidentUseCase,
        authenticator: AuthenticateUseCase,
        max_items: int = DEFAULT_MAX_ITEMS,
    ) -> None:
        self._record = record
        self._arrive_self = arrive_self
        self._exit_self = exit_self
        self._exit_group = exit_group
        self._record_incident = record_incident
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
            if item.get("type") not in ITEM_TYPES:
                raise InvalidCommandError(
                    f"items[{position}].type must be one of {', '.join(ITEM_TYPES)}"
                )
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
        kind = item["type"]
        occurred_at = _parse_occurred_at(item.get("occurred_at"))
        client_uuid = _parse_client_uuid(item.get("client_uuid"))
        if kind == "attendance":
            entries = _parse_entries({"records": [item]})
            batch = self._record.execute(
                RecordAttendanceCommand(principal=principal, entries=entries)
            )
            entry = batch.entries[0]
            return entry.employee_id in batch.duplicates, {"attendance": _attendance_to_dict(entry)}
        if kind == "attendance_self":
            arrival = self._arrive_self.execute(
                ArriveSelfCommand(principal=principal, occurred_at=occurred_at, client_uuid=client_uuid)
            )
            return arrival.duplicate, {
                "attendance": _attendance_to_dict(arrival.entry),
                "schedule_missing": arrival.schedule_missing,
            }
        if kind == "attendance_exit":
            if item.get("employee_id") is None:
                exit_ = self._exit_self.execute(
                    ExitSelfCommand(principal=principal, occurred_at=occurred_at, client_uuid=client_uuid)
                )
                return exit_.duplicate, {"attendance": _attendance_to_dict(exit_.entry)}
            batch = self._exit_group.execute(
                ExitAttendanceCommand(
                    principal=principal,
                    items=(ExitItem(item.get("employee_id"), client_uuid),),
                    occurred_at=occurred_at,
                )
            )
            entry = batch.entries[0]
            return entry.employee_id in batch.duplicates, {"attendance": _attendance_to_dict(entry)}
        recorded = self._record_incident.execute(
            RecordIncidentCommand(
                principal=principal,
                incident_type_id=item.get("incident_type_id"),
                employee_ids=item.get("employee_ids"),
                description=item.get("description"),
                occurred_at=occurred_at,
                client_uuid=client_uuid,
            )
        )
        return recorded.duplicate, {"incident": _incident_to_dict(recorded.incident)}
