from dataclasses import replace
from datetime import datetime, timezone

import psycopg
from psycopg_pool import ConnectionPool

from src.domain.models.access import Scope
from src.domain.models.capacitation import Capacitation
from src.domain.models.capacitation_view import CapacitationView
from src.domain.models.employee import RecordMetadata
from src.domain.ports.capacitation_repository import CapacitationRepository
from src.infrastructure.repository.pg_errors import translate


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
            try:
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
                capacitation_id, subsidiary_id = conn.execute(
                    """
                    INSERT INTO Capacitation
                        (record_meta_id, name, description, subsidiary_id, starts_at, due_at)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    RETURNING id, subsidiary_id
                    """,
                    (
                        meta_id,
                        capacitation.name,
                        capacitation.description,
                        capacitation.subsidiary_id,  # None: the trigger uses the creator's site
                        capacitation.starts_at,
                        capacitation.due_at,
                    ),
                ).fetchone()
            except psycopg.errors.IntegrityError as exc:
                raise translate(exc) from exc
        return replace(
            capacitation,
            id=capacitation_id,
            subsidiary_id=subsidiary_id,
            metadata=replace(meta, id=meta_id),
        )

    def find_by_id(self, capacitation_id: int) -> Capacitation | None:
        with self._pool.connection() as conn:
            row = conn.execute(
                _SELECT + " WHERE c.id = %s", (capacitation_id,)
            ).fetchone()
        return None if row is None else _to_capacitation(row)

    def list(self, scope: Scope) -> list[CapacitationView]:
        with self._pool.connection() as conn:
            rows = conn.execute(
                _SELECT_NAMED
                + """
                WHERE (%s::int IS NULL
                       OR c.subsidiary_id = %s::int
                       OR (%s AND c.subsidiary_id = 0))
                ORDER BY c.id
                """,
                (scope.subsidiary_id, scope.subsidiary_id, scope.include_foundation),
            ).fetchall()
        return [CapacitationView(_to_capacitation(r[:-1]), r[-1]) for r in rows]


_SELECT = """
    SELECT c.id, c.name, c.description,
           m.id, m.created_by, m.lastly_updated_by,
           m.created_at, m.lastly_updated_at, m.active,
           c.subsidiary_id, c.starts_at, c.due_at
    FROM Capacitation c
    JOIN RecordMetadata m ON m.id = c.record_meta_id
"""

# Same columns plus the creator's name as the last one.
_SELECT_NAMED = """
    SELECT c.id, c.name, c.description,
           m.id, m.created_by, m.lastly_updated_by,
           m.created_at, m.lastly_updated_at, m.active,
           c.subsidiary_id, c.starts_at, c.due_at,
           e.name
    FROM Capacitation c
    JOIN RecordMetadata m ON m.id = c.record_meta_id
    LEFT JOIN Employee e ON e.id = m.created_by
"""


def _to_capacitation(row) -> Capacitation:
    (id_, name, description, meta_id, created_by, updated_by,
     created_at, updated_at, active, subsidiary_id, starts_at, due_at) = row
    return Capacitation(
        id=id_,
        subsidiary_id=subsidiary_id,
        starts_at=starts_at,
        due_at=due_at,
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
