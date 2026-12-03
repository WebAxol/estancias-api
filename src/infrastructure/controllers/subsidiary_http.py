from typing import Any

from fastapi.responses import JSONResponse

from src.application.subsidiary.get.get_command import GetSubsidiaryCommand
from src.application.subsidiary.get.get_usecase import GetSubsidiaryUseCase
from src.application.subsidiary.list.list_command import ListSubsidiariesCommand
from src.application.subsidiary.list.list_usecase import ListSubsidiariesUseCase
from src.application.subsidiary.rooms.create.create_command import CreateRoomCommand
from src.application.subsidiary.rooms.create.create_usecase import CreateRoomUseCase
from src.application.subsidiary.rooms.list.list_command import ListRoomsCommand
from src.application.subsidiary.rooms.list.list_usecase import ListRoomsUseCase
from src.application.subsidiary.rooms.update.update_command import UpdateRoomCommand
from src.application.subsidiary.rooms.update.update_usecase import UpdateRoomUseCase
from src.application.session.authenticate.authenticate_usecase import AuthenticateUseCase
from src.domain.models.manager_summary import ManagerSummary
from src.domain.models.subsidiary import Room, RoomView, Subsidiary
from src.infrastructure.controllers.http_common import authenticate, respond, success


def _manager_to_dict(manager: ManagerSummary | None) -> dict[str, Any] | None:
    if manager is None:
        return None
    return {"id": manager.id, "name": manager.name, "email": manager.email}


def _subsidiary_to_dict(site: Subsidiary) -> dict[str, Any]:
    return {
        "id": site.id,
        "name": site.name,
        "timezone": site.timezone,
        "latitude": site.latitude,
        "longitude": site.longitude,
        "direction": site.direction,
        "manager": _manager_to_dict(site.manager),
    }


def _room_to_dict(room: Room) -> dict[str, Any]:
    return {
        "id": room.id,
        "subsidiary_id": room.subsidiary_id,
        "name": room.name,
        "required_personal": room.required_personal,
    }


def _room_view_to_dict(view: RoomView) -> dict[str, Any]:
    return {**_room_to_dict(view.room), "assigned_count": view.assigned_count}


def _parse_optional_int(raw: str | None) -> int | str | None:
    """An int when `raw` is one, else `raw` unchanged so the command rejects it."""
    if raw is None:
        return None
    try:
        return int(raw)
    except ValueError:
        return raw


class SubsidiaryController:
    def __init__(
        self,
        list_subsidiaries: ListSubsidiariesUseCase,
        get_subsidiary: GetSubsidiaryUseCase,
        list_rooms: ListRoomsUseCase,
        create_room: CreateRoomUseCase,
        update_room: UpdateRoomUseCase,
        authenticator: AuthenticateUseCase,
    ) -> None:
        self._list_subsidiaries = list_subsidiaries
        self._get_subsidiary = get_subsidiary
        self._list_rooms = list_rooms
        self._create_room = create_room
        self._update_room = update_room
        self._authenticator = authenticator

    def list(self, authorization: str | None) -> JSONResponse:
        def action() -> JSONResponse:
            principal = authenticate(self._authenticator, authorization)
            sites = self._list_subsidiaries.execute(ListSubsidiariesCommand(principal))
            return success(
                "subsidiaries listed",
                {"subsidiaries": [_subsidiary_to_dict(s) for s in sites]},
            )

        return respond(action)

    def get(self, authorization: str | None) -> JSONResponse:
        def action() -> JSONResponse:
            principal = authenticate(self._authenticator, authorization)
            site = self._get_subsidiary.execute(GetSubsidiaryCommand(principal))
            return success("subsidiary retrieved", {"subsidiary": _subsidiary_to_dict(site)})
        return respond(action)
    def list_rooms(self, authorization: str | None, subsidiary_id: str | None) -> JSONResponse:
        def action() -> JSONResponse:
            principal = authenticate(self._authenticator, authorization)
            command = ListRoomsCommand(
                principal=principal, subsidiary_id=_parse_optional_int(subsidiary_id)
            )
            rooms = self._list_rooms.execute(command)
            return success("rooms listed", {"rooms": [_room_view_to_dict(r) for r in rooms]})

        return respond(action)

    def create_room(self, authorization: str | None, body: dict[str, Any]) -> JSONResponse:
        def action() -> JSONResponse:
            principal = authenticate(self._authenticator, authorization)
            command = CreateRoomCommand(
                principal=principal,
                name=body.get("name"),
                required_personal=body.get("required_personal"),
                subsidiary_id=body.get("subsidiary_id"),
            )
            room = self._create_room.execute(command)
            return success("room created", {"room": _room_to_dict(room)}, 201)

        return respond(action)

    def update_room(
        self, authorization: str | None, room_id: int, body: dict[str, Any]
    ) -> JSONResponse:
        def action() -> JSONResponse:
            principal = authenticate(self._authenticator, authorization)
            command = UpdateRoomCommand(
                principal=principal,
                room_id=room_id,
                name=body.get("name"),
                required_personal=body.get("required_personal"),
            )
            room = self._update_room.execute(command)
            return success("room updated", {"room": _room_to_dict(room)})

        return respond(action)
