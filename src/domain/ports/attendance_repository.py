from abc import ABC, abstractmethod
from collections.abc import Collection
from datetime import date
from uuid import UUID

from src.domain.models.attendance_entry import AttendanceEntry


class AttendanceRepository(ABC):
    @abstractmethod
    def list_by_employees_on_day(
        self, employee_ids: Collection[int], work_date: date
    ) -> list[AttendanceEntry]:
        """Return the entries of these employees whose work date is `work_date`, ordered by id.

        Returns an empty list when there are none.
        """

    @abstractmethod
    def find_by_client_uuids(self, uuids: Collection[UUID]) -> list[AttendanceEntry]:
        """Return the stored entries that carry one of these `client_uuid` values.

        Returns an empty list when none matches.
        """

    @abstractmethod
    def save_all(
        self, attendances: Collection[AttendanceEntry]
    ) -> list[AttendanceEntry]:
        """Persist new entries all together and return them with their generated `id` set.

        Either every entry is stored or none is.
        Raises AttendanceAlreadyRecordedError when an employee already has an entry of
        the same kind (arrival or exit) for that work date, and ClientUuidConflictError
        when a `client_uuid` is already stored. Both also hold against a concurrent
        request, because the database unique indexes decide.
        """
