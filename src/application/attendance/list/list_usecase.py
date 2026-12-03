from src.application.attendance.list.list_command import ListAttendanceCommand
from src.application.errors import RoomNotFoundError, SubsidiaryNotFoundError
from src.domain.models.attendance_view import EmployeeSheetRow
from src.domain.policies.access_policy import attendance_scope
from src.domain.ports.attendance_query import AttendanceQuery
from src.domain.ports.subsidiary_repository import SubsidiaryRepository


class ListAttendanceUseCase:
    def __init__(
        self, attendances: AttendanceQuery, subsidiaries: SubsidiaryRepository
    ) -> None:
        self._attendances = attendances
        self._subsidiaries = subsidiaries

    def execute(self, command: ListAttendanceCommand) -> list[EmployeeSheetRow]:
        """Return the active employees inside the caller's scope with their entries.

        A Coordinator sees only their own room, a Manager the rooms of their
        site (optionally one room) and a Director any site or room. Raises
        AccessDeniedError when the caller lacks `read.attendance.*` or asks
        for a site or room outside their scope, and SubsidiaryNotFoundError or
        RoomNotFoundError when a requested site or room does not exist.
        """
        principal = command.principal
        scope = attendance_scope(principal, command.subsidiary_id, command.room_id)
        if command.subsidiary_id is not None:
            if self._subsidiaries.find_by_id(command.subsidiary_id) is None:
                raise SubsidiaryNotFoundError("subsidiary does not exist")
        if command.room_id is not None:
            room = self._subsidiaries.find_room(command.room_id)
            if room is None or (
                scope.subsidiary_id is not None
                and room.subsidiary_id != scope.subsidiary_id
            ):
                raise RoomNotFoundError("room does not exist")
        return self._attendances.day_sheet(scope, command.date)
