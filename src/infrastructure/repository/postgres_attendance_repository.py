from collections.abc import Collection
from dataclasses import replace
from datetime import date, datetime, time, timedelta, timezone

from psycopg_pool import ConnectionPool

from src.domain.models.employee import RecordMetadata
from src.domain.models.employee_attendance import AttendanceStatus, EmployeeAttendance
from src.domain.ports.attendance_repository import AttendanceRepository


class PostgresAttendanceRepository(AttendanceRepository):
    """Stores each entry as a RecordMetadata row plus an AssistanceRecord row.

    Timestamps are `TIMESTAMP` without zone, so they are stored as naive UTC
    and returned as UTC-aware datetimes.
    """

    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def list_by_employees_on_day(
        self, employee_ids: Collection[int], day: date
    ) -> list[EmployeeAttendance]:
        ids = list(set(employee_ids))
        if not ids:
            return []
        start = datetime.combine(day, time.min)
        end = start + timedelta(days=1)
        with self._pool.connection() as conn:
            rows = conn.execute(
                """
                SELECT a.id, a.employee_id, a.status::text,
                       m.id, m.created_by, m.lastly_updated_by,
                       m.created_at, m.lastly_updated_at, m.active
                FROM AssistanceRecord a
                JOIN RecordMetadata m ON m.id = a.record_meta_id
                WHERE a.employee_id = ANY(%s)
                  AND m.created_at >= %s AND m.created_at < %s
                ORDER BY a.id
                """,
                (ids, start, end),
            ).fetchall()
        return [_to_attendance(r) for r in rows]

    def save_all(
        self, attendances: Collection[EmployeeAttendance]
    ) -> list[EmployeeAttendance]:
        stored: list[EmployeeAttendance] = []
        # One connection block is one transaction: it rolls back if any insert fails.
        with self._pool.connection() as conn:
            for attendance in attendances:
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
                        _to_naive_utc(meta.created_at),
                        _to_naive_utc(meta.lastly_updated_at),
                        meta.active,
                    ),
                ).fetchone()[0]
                attendance_id = conn.execute(
                    """
                    INSERT INTO AssistanceRecord (employee_id, record_meta_id, status)
                    VALUES (%s, %s, %s)
                    RETURNING id
                    """,
                    (attendance.employee_id, meta_id, attendance.status.value),
                ).fetchone()[0]
                stored.append(
                    replace(
                        attendance,
                        id=attendance_id,
                        metadata=replace(meta, id=meta_id),
                    )
                )
        return stored


def _to_naive_utc(value: datetime) -> datetime:
    return value.astimezone(timezone.utc).replace(tzinfo=None)


def _to_aware_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc)


def _to_attendance(row: tuple) -> EmployeeAttendance:
    (id_, employee_id, status, meta_id, created_by, updated_by,
     created_at, updated_at, active) = row
    return EmployeeAttendance(
        id=id_,
        employee_id=employee_id,
        status=AttendanceStatus(status),
        metadata=RecordMetadata(
            id=meta_id,
            created_by=created_by,
            lastly_updated_by=updated_by,
            created_at=_to_aware_utc(created_at),
            lastly_updated_at=_to_aware_utc(updated_at),
            active=active,
        ),
    )
