from dataclasses import replace

from src.application.errors import RoomNotFoundError
from src.application.subsidiary.rooms.update.update_command import UpdateRoomCommand
from src.domain.models.subsidiary import Room
from src.domain.policies.access_policy import require_site, resolve_scope
from src.domain.ports.subsidiary_repository import SubsidiaryRepository


class UpdateRoomUseCase:
    def __init__(self, subsidiaries: SubsidiaryRepository) -> None:
        self._subsidiaries = subsidiaries

    def execute(self, command: UpdateRoomCommand) -> Room:
        """Change the name or required personnel of a room (requirement 5.3).

        Raises AccessDeniedError without write.employee.* or for a room of another
        site, RoomNotFoundError when the room does not exist, and RoomNameTakenError
        (409) on a repeated name.
        """
        principal = command.principal
        resolve_scope(principal, "employee", capability="write")  # permission before lookup
        room = self._subsidiaries.find_room(command.room_id)
        if room is None or room.id <= 0:
            raise RoomNotFoundError("room does not exist")
        require_site(principal, "employee", "write", room.subsidiary_id)
        updates: dict = {}
        if command.name is not None:
            updates["name"] = command.name.strip()
        if command.required_personal is not None:
            updates["required_personal"] = command.required_personal
        updated = replace(room, **updates)
        self._subsidiaries.update_room(updated, principal.session.employee_id)
        return updated
