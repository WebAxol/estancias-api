from dataclasses import replace
from datetime import datetime, timezone

from psycopg_pool import ConnectionPool

from src.domain.models.employee import RecordMetadata
from src.domain.models.employee_capacitation import EmployeeCapacitation
from src.domain.ports.employee_capacitation_repository import (
    EmployeeCapacitationRepository,
)


class PostgresEmployeeCapacitationRepository(EmployeeCapacitationRepository):
    """Stores each assignment as a RecordMetadata row plus an EmployeeCapacitation row.

    Timestamps are `TIMESTAMP` without zone, so they are stored as naive UTC
    and returned as UTC-aware datetimes.
    """

    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def find_pending(
        self, employee_id: int, capacitation_id: int
    ) -> EmployeeCapacitation | None:
        with self._pool.connection() as conn:
            row = conn.execute(
                """
                SELECT ec.id, ec.employeeId, ec.capacitationId, ec.is_pending,
                       ec.accreditedAt, ec.expiresAt,
                       m.id, m.created_by, m.lastly_updated_by,
                       m.created_at, m.lastly_updated_at, m.active
                FROM EmployeeCapacitation ec
                JOIN RecordMetadata m ON m.id = ec.record_meta_id
                WHERE ec.employeeId = %s AND ec.capacitationId = %s AND ec.is_pending
                ORDER BY ec.id
                LIMIT 1
                """,
                (employee_id, capacitation_id),
            ).fetchone()
        return None if row is None else _to_assignment(row)

    def save(self, assignment: EmployeeCapacitation) -> EmployeeCapacitation:
        meta = assignment.metadata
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
            assignment_id = conn.execute(
                """
                INSERT INTO EmployeeCapacitation
                    (employeeId, capacitationId, record_meta_id, is_pending,
                     accreditedAt, expiresAt)
                VALUES (%s, %s, %s, %s, %s, %s)
                RETURNING id
                """,
                (
                    assignment.employee_id,
                    assignment.capacitation_id,
                    meta_id,
                    assignment.is_pending,
                    _to_naive_utc(assignment.accredited_at) if assignment.accredited_at else None,
                    _to_naive_utc(assignment.expires_at) if assignment.expires_at else None,
                ),
            ).fetchone()[0]
        return replace(assignment, id=assignment_id, metadata=replace(meta, id=meta_id))


def _to_naive_utc(value: datetime) -> datetime:
    return value.astimezone(timezone.utc).replace(tzinfo=None)


def _to_aware_utc(value: datetime | None) -> datetime | None:
    return None if value is None else value.replace(tzinfo=timezone.utc)


def _to_assignment(row: tuple) -> EmployeeCapacitation:
    (id_, employee_id, capacitation_id, is_pending, accredited_at, expires_at,
     meta_id, created_by, updated_by, created_at, updated_at, active) = row
    return EmployeeCapacitation(
        id=id_,
        employee_id=employee_id,
        capacitation_id=capacitation_id,
        is_pending=is_pending,
        accredited_at=_to_aware_utc(accredited_at),
        expires_at=_to_aware_utc(expires_at),
        metadata=RecordMetadata(
            id=meta_id,
            created_by=created_by,
            lastly_updated_by=updated_by,
            created_at=_to_aware_utc(created_at),
            lastly_updated_at=_to_aware_utc(updated_at),
            active=active,
        ),
    )
