from dataclasses import replace
from datetime import date, datetime, timezone

import psycopg
from psycopg_pool import ConnectionPool

from src.domain.models.employee import RecordMetadata
from src.domain.models.capacitation_view import AssignmentFilter, AssignmentView
from src.domain.models.employee_capacitation import EmployeeCapacitation
from src.domain.models.paging import Page, PageResult
from src.domain.ports.employee_capacitation_repository import (
    EmployeeCapacitationRepository,
)
from src.infrastructure.repository.pg_errors import translate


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
                _SELECT
                + """
                WHERE ec.employeeId = %s AND ec.capacitationId = %s AND ec.is_pending
                ORDER BY ec.id
                LIMIT 1
                """,
                (employee_id, capacitation_id),
            ).fetchone()
        return None if row is None else _to_assignment(row)

    def find_by_id(self, assignment_id: int) -> EmployeeCapacitation | None:
        with self._pool.connection() as conn:
            row = conn.execute(
                _SELECT + " WHERE ec.id = %s", (assignment_id,)
            ).fetchone()
        return None if row is None else _to_assignment(row)

    def save(self, assignment: EmployeeCapacitation) -> EmployeeCapacitation:
        meta = assignment.metadata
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
                assignment_id = conn.execute(
                    """
                    INSERT INTO EmployeeCapacitation
                        (employeeId, capacitationId, record_meta_id, is_pending,
                         accreditedAt, expiresAt, due_at)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    RETURNING id
                    """,
                    (
                        assignment.employee_id,
                        assignment.capacitation_id,
                        meta_id,
                        assignment.is_pending,
                        _to_naive_utc(assignment.accredited_at) if assignment.accredited_at else None,
                        _to_naive_utc(assignment.expires_at) if assignment.expires_at else None,
                        assignment.due_at,
                    ),
                ).fetchone()[0]
            except psycopg.errors.IntegrityError as exc:
                raise translate(exc) from exc
        return replace(assignment, id=assignment_id, metadata=replace(meta, id=meta_id))

    def complete(self, assignment_id: int, at: datetime) -> EmployeeCapacitation | None:
        naive_at = _to_naive_utc(at)
        with self._pool.connection() as conn:
            # The `is_pending` condition makes a second completion a no-op even
            # when two requests race: only one UPDATE matches the row.
            done = conn.execute(
                """
                UPDATE EmployeeCapacitation
                SET is_pending = FALSE, accreditedAt = %s
                WHERE id = %s AND is_pending
                RETURNING record_meta_id, employeeId
                """,
                (naive_at, assignment_id),
            ).fetchone()
            if done is None:
                return None
            conn.execute(
                "UPDATE RecordMetadata SET lastly_updated_at = %s, lastly_updated_by = %s "
                "WHERE id = %s",
                (naive_at, done[1], done[0]),
            )
            row = conn.execute(
                _SELECT + " WHERE ec.id = %s", (assignment_id,)
            ).fetchone()
        return _to_assignment(row)

    def list_for_employee(
        self, employee_id: int, pending_only: bool, today: date
    ) -> list[AssignmentView]:
        with self._pool.connection() as conn:
            rows = conn.execute(
                _SELECT_VIEW
                + """
                WHERE ec.employeeId = %s AND (NOT %s OR ec.is_pending)
                ORDER BY ec.id
                """,
                (today, employee_id, pending_only),
            ).fetchall()
        return [_to_view(r) for r in rows]

    def list(
        self, filter: AssignmentFilter, page: Page
    ) -> PageResult[AssignmentView]:
        # The CTE filters once. The outer query adds the total and one page, and
        # still returns a row (with NULL columns) when the page is empty.
        sql = (
            "WITH filtered AS ("
            + _SELECT_VIEW
            + """
                WHERE (%s::int IS NULL OR emp.subsidiary_id = %s::int)
                  AND (%s::int IS NULL OR emp.subsidiary_id = %s::int)
                  AND (%s::int IS NULL OR ec.capacitationId = %s::int)
                  AND (%s::int IS NULL OR ec.employeeId = %s::int)
                  AND (%s::bool IS NULL OR ec.is_pending = %s::bool)
                  AND (%s::bool IS NULL OR """
            + _OVERDUE
            + """ = %s::bool)
            )
            SELECT (SELECT count(*) FROM filtered) AS total, p.*
            FROM (SELECT 1) one
            LEFT JOIN (
                SELECT * FROM filtered ORDER BY 1 LIMIT %s OFFSET %s
            ) p ON true
            """
        )
        today = filter.today
        scope_site = filter.scope.subsidiary_id
        params = (
            today,
            scope_site, scope_site,
            filter.subsidiary_id, filter.subsidiary_id,
            filter.capacitation_id, filter.capacitation_id,
            filter.employee_id, filter.employee_id,
            filter.is_pending, filter.is_pending,
            filter.overdue, today, filter.overdue,
            page.limit, page.offset,
        )
        with self._pool.connection() as conn:
            rows = conn.execute(sql, params).fetchall()
        items = tuple(_to_view(r[1:]) for r in rows if r[1] is not None)
        return PageResult(items=items, total=rows[0][0], page=page)


def _to_naive_utc(value: datetime) -> datetime:
    return value.astimezone(timezone.utc).replace(tzinfo=None)


def _to_aware_utc(value: datetime | None) -> datetime | None:
    return None if value is None else value.replace(tzinfo=timezone.utc)


_COLUMNS = """
    ec.id, ec.employeeId, ec.capacitationId, ec.is_pending,
    ec.accreditedAt, ec.expiresAt,
    m.id, m.created_by, m.lastly_updated_by,
    m.created_at, m.lastly_updated_at, m.active,
    ec.due_at
"""
_N_COLUMNS = 13

_SELECT = f"""
    SELECT {_COLUMNS}
    FROM EmployeeCapacitation ec
    JOIN RecordMetadata m ON m.id = ec.record_meta_id
"""

# Pending and past its effective deadline. The first `%s` of the statement
# (the day to compare with) belongs to the select list, the second one to this
# expression when it is used in a filter.
_OVERDUE = "COALESCE(ec.is_pending AND COALESCE(ec.due_at, c.due_at) < %s::date, FALSE)"

# Assignment columns, then employee name, course name, course deadline, overdue,
# and the ordering id. Takes the day to compare with as its only parameter.
_SELECT_VIEW = f"""
    SELECT {_COLUMNS},
           emp.name, c.name, c.due_at,
           COALESCE(ec.is_pending AND COALESCE(ec.due_at, c.due_at) < %s::date, FALSE)
    FROM EmployeeCapacitation ec
    JOIN RecordMetadata m ON m.id = ec.record_meta_id
    JOIN Employee emp ON emp.id = ec.employeeId
    JOIN Capacitation c ON c.id = ec.capacitationId
"""


def _to_view(row: tuple) -> AssignmentView:
    employee_name, capacitation_name, course_due_at, overdue = row[_N_COLUMNS:]
    return AssignmentView(
        assignment=_to_assignment(row[:_N_COLUMNS]),
        employee_name=employee_name,
        capacitation_name=capacitation_name,
        course_due_at=course_due_at,
        overdue=overdue,
    )


def _to_assignment(row: tuple) -> EmployeeCapacitation:
    (id_, employee_id, capacitation_id, is_pending, accredited_at, expires_at,
     meta_id, created_by, updated_by, created_at, updated_at, active, due_at) = row
    return EmployeeCapacitation(
        id=id_,
        employee_id=employee_id,
        capacitation_id=capacitation_id,
        due_at=due_at,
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
