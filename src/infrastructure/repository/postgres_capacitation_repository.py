from dataclasses import replace
from datetime import datetime, timezone

from psycopg_pool import ConnectionPool

from src.domain.models.capacitation import Capacitation
from src.domain.models.employee import RecordMetadata
from src.domain.ports.capacitation_repository import CapacitationRepository


class PostgresCapacitationRepository(CapacitationRepository):
    """Stores each capacitation as a RecordMetadata row plus a Capacitation row.

    Timestamps are `TIMESTAMP` without zone, so they are stored as naive UTC.
    """

    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def save(self, capacitation: Capacitation) -> Capacitation:
        meta = capacitation.metadata
        # One connection block is one transaction: both inserts succeed or neither does.
        with self._pool.connection() as conn:
            meta_id = conn.execute(
                """
                INSERT INTO RecordMetadata
                    (created_by, lastly_updated_by, created_at, lastly_updated_at, active)
                VALUES (%s, %s, %s, %s, %s)
                RETURNING id
                """,
                (
                    meta.created_by,
                    meta.lastly_updated_by,
                    _to_naive_utc(meta.created_at),
                    _to_naive_utc(meta.lastly_updated_at),
                    meta.active,
                ),
            ).fetchone()[0]
            capacitation_id = conn.execute(
                """
                INSERT INTO Capacitation (record_meta_id, name, description)
                VALUES (%s, %s, %s)
                RETURNING id
                """,
                (meta_id, capacitation.name, capacitation.description),
            ).fetchone()[0]
        return replace(
            capacitation, id=capacitation_id, metadata=replace(meta, id=meta_id)
        )

    def find_by_id(self, capacitation_id: int) -> Capacitation | None:
        with self._pool.connection() as conn:
            row = conn.execute(
                _SELECT + " WHERE c.id = %s", (capacitation_id,)
            ).fetchone()
        return None if row is None else _to_capacitation(row)

    def list_all(self) -> list[Capacitation]:
        with self._pool.connection() as conn:
            rows = conn.execute(_SELECT + " ORDER BY c.id").fetchall()
        return [_to_capacitation(row) for row in rows]


_SELECT = """
    SELECT c.id, c.name, c.description,
           m.id, m.created_by, m.lastly_updated_by,
           m.created_at, m.lastly_updated_at, m.active
    FROM Capacitation c
    JOIN RecordMetadata m ON m.id = c.record_meta_id
"""


def _to_capacitation(row) -> Capacitation:
    (id_, name, description, meta_id, created_by, updated_by,
     created_at, updated_at, active) = row
    return Capacitation(
        id=id_,
        name=name,
        description=description or "",
        metadata=RecordMetadata(
            id=meta_id,
            created_by=created_by,
            lastly_updated_by=updated_by,
            created_at=created_at.replace(tzinfo=timezone.utc),
            lastly_updated_at=updated_at.replace(tzinfo=timezone.utc),
            active=active,
        ),
    )


def _to_naive_utc(value: datetime) -> datetime:
    return value.astimezone(timezone.utc).replace(tzinfo=None)
