from dataclasses import replace
from datetime import timedelta

import pytest

from src.domain.models.employee_attendance import AttendanceStatus as S
from src.infrastructure.repository.postgres_attendance_repository import (
    PostgresAttendanceRepository,
)
from tests.fakes import NOW, make_attendance as _make


def make_attendance(employee_id, status=S.ON_TIME, at=NOW, author=None):
    """Like the shared helper, but `created_by` must be a real employee (foreign key)."""
    entry = _make(employee_id, status, at)
    author = author or employee_id
    return replace(
        entry, metadata=replace(entry.metadata, created_by=author, lastly_updated_by=author)
    )


@pytest.fixture
def repo(clean_pg):
    with clean_pg.connection() as conn:
        conn.execute("INSERT INTO Subsidiary (name) VALUES ('S1')")
        conn.execute(
            "INSERT INTO Employee (subsidiary_id, roleId, name, email, password_hash) "
            "SELECT uniqueId, 1, 'E' || n, 'e' || n || '@x.com', 'h' "
            "FROM Subsidiary, generate_series(1, 3) n WHERE uniqueId > 0"
        )
    return PostgresAttendanceRepository(clean_pg)


@pytest.fixture
def ids(clean_pg, repo):
    with clean_pg.connection() as conn:
        return [r[0] for r in conn.execute("SELECT id FROM Employee ORDER BY id")]


def test_save_all_assigns_ids_and_round_trips(repo, ids):
    first, second = ids[0], ids[1]
    saved = repo.save_all([make_attendance(first), make_attendance(second, S.LATE)])
    assert saved[0].id is not None and saved[1].id == saved[0].id + 1
    assert saved[0].metadata.id is not None
    found = repo.list_by_employees_on_day([first, second], NOW.date())
    assert found == saved
    assert found[0].registered_at == NOW and found[0].registered_at.tzinfo is not None


def test_list_filters_by_employee_and_day(repo, ids):
    a, b, c = ids
    repo.save_all(
        [
            make_attendance(a),
            make_attendance(b),
            make_attendance(a, S.LATE, at=NOW - timedelta(days=1)),
        ]
    )
    found = repo.list_by_employees_on_day([a], NOW.date())
    assert [(x.employee_id, x.status) for x in found] == [(a, S.ON_TIME)]
    assert repo.list_by_employees_on_day([c], NOW.date()) == []
    assert repo.list_by_employees_on_day([], NOW.date()) == []


def test_save_all_is_all_or_nothing(repo, ids):
    with pytest.raises(Exception):
        repo.save_all([make_attendance(ids[0]), make_attendance(999_999)])
    assert repo.list_by_employees_on_day(ids, NOW.date()) == []
