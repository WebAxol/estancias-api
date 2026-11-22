from collections.abc import Collection
from dataclasses import replace
from datetime import date, timezone
from threading import Lock

from src.domain.models.employee_attendance import EmployeeAttendance
from src.domain.ports.attendance_repository import AttendanceRepository


class MemoryAttendanceRepository(AttendanceRepository):
    """Process-local storage. Data is lost on restart."""

    def __init__(self) -> None:
        self._items: list[EmployeeAttendance] = []
        self._next_id = 1
        self._lock = Lock()

    def list_by_employees_on_day(
        self, employee_ids: Collection[int], day: date
    ) -> list[EmployeeAttendance]:
        ids = set(employee_ids)
        with self._lock:
            return [
                a
                for a in self._items
                if a.employee_id in ids
                and a.registered_at.astimezone(timezone.utc).date() == day
            ]

    def save_all(
        self, attendances: Collection[EmployeeAttendance]
    ) -> list[EmployeeAttendance]:
        with self._lock:
            stored = []
            for attendance in attendances:
                stored.append(replace(attendance, id=self._next_id))
                self._next_id += 1
            self._items.extend(stored)
            return list(stored)
