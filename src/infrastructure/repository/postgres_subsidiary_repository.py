from __future__ import annotations

import psycopg
from psycopg_pool import ConnectionPool

from src.domain.models.access import Scope
from src.domain.models.subsidiary import Room, RoomView, Subsidiary
from src.domain.ports.subsidiary_repository import SubsidiaryRepository
from src.infrastructure.repository.pg_errors import translate


class PostgresSubsidiaryRepository(SubsidiaryRepository):
    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def find_by_id(self, subsidiary_id: int) -> Subsidiary | None:
        with self._pool.connection() as conn:
            row = conn.execute(
                "SELECT uniqueId, name, timezone, latitude, longitude, direction FROM Subsidiary WHERE uniqueId = %s",
                (subsidiary_id,),
            ).fetchone()
        return None if row is None else _to_subsidiary(row)

    def list(self, scope: Scope) -> list[Subsidiary]:
        with self._pool.connection() as conn:
            rows = conn.execute(
                """
                SELECT uniqueId, name, timezone, latitude, longitude, direction FROM Subsidiary
                WHERE uniqueId > 0 AND (%s::int IS NULL OR uniqueId = %s::int)
                ORDER BY uniqueId
                """,
                (scope.subsidiary_id, scope.subsidiary_id),
            ).fetchall()
        return [_to_subsidiary(r) for r in rows]

    def find_room(self, room_id: int) -> Room | None:
        with self._pool.connection() as conn:
            row = conn.execute(
                """
                SELECT uniqueId, subsidiary_id, name, required_personal
                FROM Room WHERE uniqueId = %s
                """,
                (room_id,),
            ).fetchone()
        return None if row is None else _to_room(row)

    def list_rooms(self, scope: Scope) -> list[RoomView]:
        with self._pool.connection() as conn:
            rows = conn.execute(
                """
                SELECT r.uniqueId, r.subsidiary_id, r.name, r.required_personal,
                       (SELECT count(*) FROM Employee e
                        WHERE e.room_id = r.uniqueId AND e.terminated_at IS NULL)
                FROM Room r
                WHERE r.uniqueId > 0 AND r.subsidiary_id > 0
                  AND (%s::int IS NULL OR r.subsidiary_id = %s::int)
                  AND (%s::int IS NULL OR r.uniqueId = %s::int)
                ORDER BY r.uniqueId
                """,
                (scope.subsidiary_id, scope.subsidiary_id, scope.room_id, scope.room_id),
            ).fetchall()
        return [RoomView(room=_to_room(r), assigned_count=r[4]) for r in rows]

    def save_room(self, room: Room, actor_id: int | None) -> Room:
        try:
            with self._pool.connection() as conn:
                row = conn.execute(
                    """
                    INSERT INTO Room (subsidiary_id, name, required_personal)
                    VALUES (%s, %s, %s)
                    RETURNING uniqueId, subsidiary_id, name, required_personal
                    """,
                    (room.subsidiary_id, room.name, room.required_personal),
                ).fetchone()
        except psycopg.errors.IntegrityError as exc:
            raise translate(exc) from exc
        return _to_room(row)

    def update_room(self, room: Room, actor_id: int | None) -> None:
        try:
            with self._pool.connection() as conn:
                conn.execute(
                    "UPDATE Room SET name = %s, required_personal = %s WHERE uniqueId = %s",
                    (room.name, room.required_personal, room.id),
                )
        except psycopg.errors.IntegrityError as exc:
            raise translate(exc) from exc


def _to_subsidiary(row: tuple) -> Subsidiary:
    return Subsidiary(
        id=row[0],
        name=row[1],
        timezone=row[2],
        latitude=row[3],
        longitude=row[4],
        direction=row[5],
    )
def _to_room(row: tuple) -> Room:
    return Room(id=row[0], subsidiary_id=row[1], name=row[2], required_personal=row[3])
