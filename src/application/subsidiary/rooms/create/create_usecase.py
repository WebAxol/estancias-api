from src.application.errors import InvalidCommandError, SubsidiaryNotFoundError
from src.application.subsidiary.rooms.create.create_command import CreateRoomCommand
from src.domain.models.subsidiary import Room
from src.domain.policies.access_policy import require_site, resolve_scope
from src.domain.ports.subsidiary_repository import SubsidiaryRepository


class CreateRoomUseCase:
    def __init__(self, subsidiaries: SubsidiaryRepository) -> None:
        self._subsidiaries = subsidiaries

    def execute(self, command: CreateRoomCommand) -> Room:
        """Create a room in the caller's site, or in any site with the global permission (requirement 5.3).

        Raises AccessDeniedError without write.employee.* or for another site,
        InvalidCommandError when a global caller gives no site, SubsidiaryNotFoundError
        when the site does not exist, and RoomNameTakenError (409) on a repeated name.
        """
        principal = command.principal
        scope = resolve_scope(principal, "employee", capability="write")
        site_id = command.subsidiary_id
        if site_id is None:
            site_id = scope.subsidiary_id  # the caller's own site for a local caller
        if site_id is None:
            raise InvalidCommandError("subsidiary_id is required")
        require_site(principal, "employee", "write", site_id)
        if site_id <= 0 or self._subsidiaries.find_by_id(site_id) is None:
            raise SubsidiaryNotFoundError("subsidiary does not exist")
        room = Room(
            id=0,
            subsidiary_id=site_id,
            name=command.name.strip(),
            required_personal=command.required_personal,
        )
        return self._subsidiaries.save_room(room, principal.session.employee_id)
