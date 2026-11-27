from src.application.attendance.history.history_command import AttendanceHistoryCommand
from src.application.errors import RoomNotFoundError, SubsidiaryNotFoundError
from src.domain.models.attendance_view import AttendanceHistoryFilter, AttendanceView
from src.domain.models.paging import PageResult
from src.domain.policies.access_policy import attendance_scope
from src.domain.ports.attendance_query import AttendanceQuery
from src.domain.ports.subsidiary_repository import SubsidiaryRepository


class AttendanceHistoryUseCase:
    def __init__(
        self, attendances: AttendanceQuery, subsidiaries: SubsidiaryRepository
    ) -> None:
        self._attendances = attendances
        self._subsidiaries = subsidiaries

    def execute(self, command: AttendanceHistoryCommand) -> PageResult[AttendanceView]:
        """Return one page of attendance entries with the registering employee's name.

        A Coordinator sees only their own room, a Manager their own site and a
        Director every site. Raises AccessDeniedError when the caller lacks
        `read.attendance.*` or asks for a site or room outside their scope, and
        SubsidiaryNotFoundError or RoomNotFoundError when a requested site or
        room does not exist.
        """
        scope = attendance_scope(
            command.principal, command.subsidiary_id, command.room_id
        )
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
        return self._attendances.history(
            AttendanceHistoryFilter(
                scope=scope,
                date_from=command.date_from,
                date_to=command.date_to,
                employee_id=command.employee_id,
                status=command.status,
                room_id=command.room_id,
            ),
            command.page,
        )
