from abc import ABC, abstractmethod
from collections.abc import Collection
from datetime import date

from src.domain.models.employee_attendance import EmployeeAttendance


class AttendanceRepository(ABC):
    @abstractmethod
    def list_by_employees_on_day(
        self, employee_ids: Collection[int], day: date
    ) -> list[EmployeeAttendance]:
        """Return the entries of these employees registered on `day` (UTC date).

        Returns an empty list when there are none.
        """

    @abstractmethod
    def save_all(
        self, attendances: Collection[EmployeeAttendance]
    ) -> list[EmployeeAttendance]:
        """Persist new entries all together and return them with their generated `id` set.

        Either every entry is stored or none is.
        """
