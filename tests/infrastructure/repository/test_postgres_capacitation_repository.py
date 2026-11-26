import pytest

from src.infrastructure.repository.postgres_capacitation_repository import (
    PostgresCapacitationRepository,
)
from src.domain.models.capacitation import Capacitation
from src.domain.models.employee import RecordMetadata
from tests.fakes import NOW


def make_capacitation(name="Fire safety") -> Capacitation:
    meta = RecordMetadata(
        created_by=10, lastly_updated_by=10, created_at=NOW, lastly_updated_at=NOW
    )
    return Capacitation(name=name, description="Annual course", metadata=meta)


@pytest.fixture
def repo(clean_pg):
    with clean_pg.connection() as conn:
        conn.execute("INSERT INTO Subsidiary (name) VALUES ('S1')")
        conn.execute(
            "INSERT INTO Employee (subsidiary_id, roleId, name, email, password_hash) "
            "SELECT uniqueId, 1, 'E1', 'e1@x.com', 'h' FROM Subsidiary WHERE uniqueId > 0"
        )
        conn.execute("TRUNCATE Capacitation RESTART IDENTITY CASCADE")
    return PostgresCapacitationRepository(clean_pg)


def test_save_persists_capacitation_and_metadata(repo, clean_pg):
    with clean_pg.connection() as conn:
        author = conn.execute("SELECT id FROM Employee").fetchone()[0]
    entry = make_capacitation()
    entry = type(entry)(
        name=entry.name,
        description=entry.description,
        metadata=type(entry.metadata)(
            created_by=author,
            lastly_updated_by=author,
            created_at=entry.metadata.created_at,
            lastly_updated_at=entry.metadata.lastly_updated_at,
        ),
    )

    saved = repo.save(entry)

    assert saved.id is not None and saved.metadata.id is not None
    with clean_pg.connection() as conn:
        row = conn.execute(
            "SELECT c.name, c.description, m.created_by FROM Capacitation c "
            "JOIN RecordMetadata m ON m.id = c.record_meta_id WHERE c.id = %s",
            (saved.id,),
        ).fetchone()
    assert row == ("Fire safety", "Annual course", author)
