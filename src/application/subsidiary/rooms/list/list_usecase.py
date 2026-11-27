from src.application.subsidiary.rooms.list.list_command import ListRoomsCommand
from src.domain.models.subsidiary import RoomView
from src.domain.policies.access_policy import resolve_scope
from src.domain.ports.subsidiary_repository import SubsidiaryRepository


class ListRoomsUseCase:
    def __init__(self, subsidiaries: SubsidiaryRepository) -> None:
        self._subsidiaries = subsidiaries

    def execute(self, command: ListRoomsCommand) -> list[RoomView]:
        """Return the rooms inside the caller's scope with their assigned counts (requirement 5.2).

        Raises AccessDeniedError without a read.employee permission or when a local
        caller asks for another site.
        """
        scope = resolve_scope(command.principal, "employee", command.subsidiary_id)
        return self._subsidiaries.list_rooms(scope)
