import pytest

from src.infrastructure.repository.postgres_capacitation_repository import (
    PostgresCapacitationRepository,
)
from src.infrastructure.repository.postgres_employee_capacitation_repository import (
    PostgresEmployeeCapacitationRepository,
)
from tests.application.capacitation.assign.test_assign_usecase import make_assignment
from src.domain.models.employee import RecordMetadata
from tests.fakes import NOW, make_capacitation


@pytest.fixture
def seeded(clean_pg):
    with clean_pg.connection() as conn:
        conn.execute("INSERT INTO Subsidiary (name) VALUES ('S1')")
        conn.execute(
            "INSERT INTO Employee (subsidiary_id, roleId, name, email, password_hash) "
            "SELECT uniqueId, 1, 'E1', 'e1@x.com', 'h' FROM Subsidiary WHERE uniqueId > 0"
        )
        conn.execute("TRUNCATE Capacitation RESTART IDENTITY CASCADE")
        employee = conn.execute("SELECT id FROM Employee").fetchone()[0]
    capacitation = PostgresCapacitationRepository(clean_pg).save(
        make_capacitation(id=None, metadata=_metadata(employee))
    )
    return clean_pg, employee, capacitation


def _metadata(author):
    return RecordMetadata(
        created_by=author, lastly_updated_by=author, created_at=NOW, lastly_updated_at=NOW
    )


def test_capacitation_find_by_id(seeded):
    pool, employee, capacitation = seeded
    repo = PostgresCapacitationRepository(pool)
    found = repo.find_by_id(capacitation.id)
    assert (found.id, found.name, found.metadata.created_by) == (
        capacitation.id, "Fire safety", employee,
    )
    assert repo.find_by_id(9999) is None


def test_save_and_find_pending(seeded):
    pool, employee, capacitation = seeded
    repo = PostgresEmployeeCapacitationRepository(pool)
    assert repo.find_pending(employee, capacitation.id) is None
    saved = repo.save(
        make_assignment(
            employee_id=employee,
            capacitation_id=capacitation.id,
            metadata=_metadata(employee),
        )
    )
    assert saved.id is not None and saved.metadata.id is not None
    found = repo.find_pending(employee, capacitation.id)
    assert found.id == saved.id
    assert found.is_pending and found.accredited_at is None
    assert found.metadata.created_at == NOW
