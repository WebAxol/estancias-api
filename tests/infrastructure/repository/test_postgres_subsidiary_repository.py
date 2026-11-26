import pytest

from src.infrastructure.repository.postgres_subsidiary_repository import (
    PostgresSubsidiaryRepository,
)


@pytest.fixture
def repo(pg_pool):
    return PostgresSubsidiaryRepository(pg_pool)


def test_find_by_id_and_find_room(repo, pg_pool):
    with pg_pool.connection() as conn:
        site = conn.execute(
            "INSERT INTO Subsidiary (name) VALUES ('S-find') RETURNING uniqueId"
        ).fetchone()[0]
        room = conn.execute(
            "INSERT INTO Room (subsidiary_id, name, required_personal) "
            "VALUES (%s, 'R-find', 3) RETURNING uniqueId",
            (site,),
        ).fetchone()[0]
    found = repo.find_by_id(site)
    assert (found.id, found.name) == (site, "S-find") and found.timezone
    found_room = repo.find_room(room)
    assert (found_room.subsidiary_id, found_room.required_personal) == (site, 3)
    assert repo.find_by_id(99999) is None and repo.find_room(99999) is None
