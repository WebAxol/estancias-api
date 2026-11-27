from dataclasses import replace
from datetime import datetime, timezone
from uuid import UUID

import psycopg
from psycopg_pool import ConnectionPool

from src.domain.models.employee import RecordMetadata
from src.domain.models.incident import Incident
from src.domain.ports.incident_repository import IncidentRepository
from src.infrastructure.repository.pg_errors import translate

# Columns read for every incident, in the order `to_incident` expects. The employees
# come as one array, in the order they were stored.
INCIDENT_COLUMNS = """
    i.id, i.type, i.subsidiary_id, i.occurred_at, i.description, i.client_uuid,
    (SELECT array_agg(ei.employeeId ORDER BY ei.id)
       FROM EmployeeIncident ei WHERE ei.incidentId = i.id),
    m.id, m.created_by, m.lastly_updated_by,
    m.created_at, m.lastly_updated_at, m.active
"""

N_INCIDENT_COLUMNS = 13

_SELECT = f"""
    SELECT {INCIDENT_COLUMNS}
    FROM Incident i
    JOIN RecordMetadata m ON m.id = i.record_meta_id
"""


class PostgresIncidentRepository(IncidentRepository):
    """Stores each incident as a RecordMetadata row, an Incident row and one
    EmployeeIncident row per implicated employee, all in one transaction.
    """

    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def save(self, incident: Incident) -> Incident:
        # One connection block is one transaction: it commits when the block ends and
        # rolls back when anything inside raises, including the translated error.
        with self._pool.connection() as conn:
            try:
                return _insert(conn, incident)
            except psycopg.errors.IntegrityError as exc:
                raise translate(exc) from exc

    def find_by_client_uuid(self, client_uuid: UUID) -> Incident | None:
        with self._pool.connection() as conn:
            row = conn.execute(
                f"{_SELECT} WHERE i.client_uuid = %s", (client_uuid,)
            ).fetchone()
        return to_incident(row) if row else None


def _insert(conn: psycopg.Connection, incident: Incident) -> Incident:
    meta = incident.metadata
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
            meta.created_at,
            meta.lastly_updated_at,
            meta.active,
        ),
    ).fetchone()[0]
    # A NULL subsidiary_id is filled by the trigger with the creator's site.
    incident_id, subsidiary_id, occurred_at = conn.execute(
        """
        INSERT INTO Incident
            (record_meta_id, type, subsidiary_id, occurred_at, description, client_uuid)
        VALUES (%s, %s, %s, COALESCE(%s::timestamptz, now()), %s, %s)
        RETURNING id, subsidiary_id, occurred_at
        """,
        (
            meta_id,
            incident.incident_type_id,
            incident.subsidiary_id,
            incident.occurred_at,
            incident.description,
            incident.client_uuid,
        ),
    ).fetchone()
    conn.execute(
        """
        INSERT INTO EmployeeIncident (incidentId, employeeId)
        SELECT %s, e.employee_id
        FROM unnest(%s::int[]) WITH ORDINALITY AS e(employee_id, position)
        ORDER BY e.position
        """,
        (incident_id, list(incident.employee_ids)),
    )
    return replace(
        incident,
        id=incident_id,
        subsidiary_id=subsidiary_id,
        occurred_at=_utc(occurred_at),
        metadata=replace(meta, id=meta_id),
    )


def _utc(value: datetime) -> datetime:
    return value.astimezone(timezone.utc)


def to_incident(row: tuple) -> Incident:
    """Build an incident from a row selected with `INCIDENT_COLUMNS`."""
    (id_, type_id, subsidiary_id, occurred_at, description, client_uuid, employee_ids,
     meta_id, created_by, updated_by, created_at, updated_at, active) = row[:N_INCIDENT_COLUMNS]
    return Incident(
        id=id_,
        incident_type_id=type_id,
        employee_ids=tuple(employee_ids),
        subsidiary_id=subsidiary_id,
        occurred_at=_utc(occurred_at),
        description=description,
        client_uuid=client_uuid,
        metadata=RecordMetadata(
            id=meta_id,
            created_by=created_by,
            lastly_updated_by=updated_by,
            created_at=_utc(created_at),
            lastly_updated_at=_utc(updated_at),
            active=active,
        ),
    )
