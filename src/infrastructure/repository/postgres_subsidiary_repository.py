from psycopg_pool import ConnectionPool

from src.domain.models.subsidiary import Room, Subsidiary
from src.domain.ports.subsidiary_repository import SubsidiaryRepository


class PostgresSubsidiaryRepository(SubsidiaryRepository):
    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def find_by_id(self, subsidiary_id: int) -> Subsidiary | None:
        with self._pool.connection() as conn:
            row = conn.execute(
                "SELECT uniqueId, name, timezone FROM Subsidiary WHERE uniqueId = %s",
                (subsidiary_id,),
            ).fetchone()
        return None if row is None else Subsidiary(id=row[0], name=row[1], timezone=row[2])

    def find_room(self, room_id: int) -> Room | None:
        with self._pool.connection() as conn:
            row = conn.execute(
                """
                SELECT uniqueId, subsidiary_id, name, required_personal
                FROM Room WHERE uniqueId = %s
                """,
                (room_id,),
            ).fetchone()
        if row is None:
            return None
        return Room(id=row[0], subsidiary_id=row[1], name=row[2], required_personal=row[3])
