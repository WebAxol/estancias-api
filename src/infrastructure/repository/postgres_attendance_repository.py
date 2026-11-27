from collections.abc import Collection
from dataclasses import replace
from datetime import date, datetime, timezone
from uuid import UUID

import psycopg
from psycopg_pool import ConnectionPool

from src.domain.models.attendance_entry import AttendanceEntry, AttendanceStatus
from src.domain.models.employee import RecordMetadata
from src.domain.ports.attendance_repository import AttendanceRepository
from src.infrastructure.repository.pg_errors import translate

# Columns read for every entry, in the order `to_attendance` expects.
ATTENDANCE_COLUMNS = """
    a.id, a.employee_id, a.status::text, a.occurred_at, a.work_date,
    a.room_id, a.schedule_id, a.reason, a.client_uuid,
    m.id, m.created_by, m.lastly_updated_by,
    m.created_at, m.lastly_updated_at, m.active
"""
_SELECT = f"""
    SELECT {ATTENDANCE_COLUMNS}
    FROM AssistanceRecord a
    JOIN RecordMetadata m ON m.id = a.record_meta_id
"""


class PostgresAttendanceRepository(AttendanceRepository):
    """Stores each entry as a RecordMetadata row plus an AssistanceRecord row.

    All timestamps are TIMESTAMPTZ. Entries are found by `work_date`, the calendar
    day in the site's time zone that the database fills in or the caller sets.
    """

    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def list_by_employees_on_day(
        self, employee_ids: Collection[int], work_date: date
    ) -> list[AttendanceEntry]:
        ids = list(set(employee_ids))
        if not ids:
            return []
        with self._pool.connection() as conn:
            rows = conn.execute(
                f"{_SELECT} WHERE a.employee_id = ANY(%s) AND a.work_date = %s ORDER BY a.id",
                (ids, work_date),
            ).fetchall()
        return [to_attendance(r) for r in rows]

    def find_by_client_uuids(self, uuids: Collection[UUID]) -> list[AttendanceEntry]:
        values = list(set(uuids))
        if not values:
            return []
        with self._pool.connection() as conn:
            rows = conn.execute(
                f"{_SELECT} WHERE a.client_uuid = ANY(%s) ORDER BY a.id", (values,)
            ).fetchall()
        return [to_attendance(r) for r in rows]

    def save_all(
        self, attendances: Collection[AttendanceEntry]
    ) -> list[AttendanceEntry]:
        stored: list[AttendanceEntry] = []
        # One connection block is one transaction: it commits when the block ends and
        # rolls back when anything inside raises, including the translated error.
        with self._pool.connection() as conn:
            try:
                for attendance in attendances:
                    stored.append(_insert(conn, attendance))
            except psycopg.errors.IntegrityError as exc:
                raise translate(exc) from exc
        return stored


def _insert(conn: psycopg.Connection, attendance: AttendanceEntry) -> AttendanceEntry:
    meta = attendance.metadata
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
    attendance_id = conn.execute(
        """
        INSERT INTO AssistanceRecord
            (employee_id, record_meta_id, status, occurred_at, work_date,
             room_id, schedule_id, reason, client_uuid)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING id
        """,
        (
            attendance.employee_id,
            meta_id,
            attendance.status.value,
            attendance.occurred_at,
            attendance.work_date,
            attendance.room_id,
            attendance.schedule_id,
            attendance.reason,
            attendance.client_uuid,
        ),
    ).fetchone()[0]
    return replace(attendance, id=attendance_id, metadata=replace(meta, id=meta_id))


def _utc(value: datetime) -> datetime:
    return value.astimezone(timezone.utc)


def to_attendance(row: tuple) -> AttendanceEntry:
    """Build an entry from a row selected with `ATTENDANCE_COLUMNS`."""
    (id_, employee_id, status, occurred_at, work_date, room_id, schedule_id,
     reason, client_uuid, meta_id, created_by, updated_by,
     created_at, updated_at, active) = row[:15]
    return AttendanceEntry(
        id=id_,
        employee_id=employee_id,
        status=AttendanceStatus(status),
        occurred_at=_utc(occurred_at),
        work_date=work_date,
        room_id=room_id,
        schedule_id=schedule_id,
        reason=reason,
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
