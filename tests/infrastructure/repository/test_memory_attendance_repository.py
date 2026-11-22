from datetime import timedelta

from src.domain.models.employee_attendance import AttendanceStatus as S
from src.infrastructure.repository.memory_attendance_repository import (
    MemoryAttendanceRepository,
)
from tests.fakes import NOW, make_attendance


def test_save_all_assigns_incrementing_ids():
    repo = MemoryAttendanceRepository()
    saved = repo.save_all([make_attendance(1), make_attendance(2)])
    assert [a.id for a in saved] == [1, 2]


def test_list_filters_by_employee_and_day():
    repo = MemoryAttendanceRepository()
    repo.save_all(
        [
            make_attendance(1),
            make_attendance(2),
            make_attendance(1, S.LATE, at=NOW - timedelta(days=1)),
        ]
    )
    found = repo.list_by_employees_on_day([1], NOW.date())
    assert [(a.employee_id, a.status) for a in found] == [(1, S.ON_TIME)]
    assert repo.list_by_employees_on_day([3], NOW.date()) == []
