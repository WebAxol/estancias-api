from datetime import date
from typing import Callable, Iterator, TypeVar

from psycopg_pool import ConnectionPool

from src.domain.models.access import Scope
from src.domain.models.report import (
    AbsenceReportRow,
    AttendanceReportRow,
    DailyReportRow,
    IncidentReportRow,
    PersonnelChangeReportRow,
    TurnoverCounts,
)
from src.domain.ports.report_query import ReportQuery

_ITERSIZE = 1000

T = TypeVar("T")

# One row per site and month. The months come from generate_series. Every count is a
# scalar subquery on an indexed column (ix_employee_change_report*, ix_assistance_day).
# A site is the current site of the employee for absences and headcount, and the site
# stored in EmployeeChange for hires and departures.
_TURNOVER = """
    WITH months AS (
        SELECT g::date AS month_start, (g + interval '1 month')::date - 1 AS month_end
        FROM generate_series(
            date_trunc('month', %s::date)::timestamp,
            date_trunc('month', %s::date)::timestamp,
            interval '1 month'
        ) g
    )
    SELECT s.uniqueId, s.name, mo.month_start,
           (SELECT count(*) FROM EmployeeChange c
             WHERE c.change_type = 'HIRED' AND c.to_subsidiary_id = s.uniqueId
               AND c.effective_date BETWEEN mo.month_start AND mo.month_end),
           (SELECT count(*) FROM EmployeeChange c
             WHERE c.change_type = 'EXEMPLEADO' AND c.from_subsidiary_id = s.uniqueId
               AND c.effective_date BETWEEN mo.month_start AND mo.month_end),
           (SELECT count(*) FROM AssistanceRecord a
              JOIN Employee e ON e.id = a.employee_id
             WHERE a.status = 'ABSENT' AND e.subsidiary_id = s.uniqueId
               AND a.work_date BETWEEN mo.month_start AND mo.month_end),
           (SELECT count(*) FROM Employee e
             WHERE e.subsidiary_id = s.uniqueId AND e.hired_at < mo.month_start
               AND (e.terminated_at IS NULL OR e.terminated_at >= mo.month_start)),
           (SELECT count(*) FROM Employee e
             WHERE e.subsidiary_id = s.uniqueId AND e.hired_at <= mo.month_end
               AND (e.terminated_at IS NULL OR e.terminated_at > mo.month_end))
    FROM Subsidiary s
    CROSS JOIN months mo
    WHERE s.uniqueId > 0 AND (%s::int IS NULL OR s.uniqueId = %s::int)
    ORDER BY s.uniqueId, mo.month_start
"""

_ATTENDANCE = """
    SELECT a.work_date, a.occurred_at, a.status::text, a.reason,
           e.id, e.name, s.uniqueId, s.name, r.uniqueId, r.name
    FROM AssistanceRecord a
    JOIN Employee e ON e.id = a.employee_id
    JOIN Subsidiary s ON s.uniqueId = e.subsidiary_id
    LEFT JOIN Room r ON r.uniqueId = a.room_id
    WHERE a.work_date BETWEEN %s AND %s
      AND (%s::int IS NULL OR e.subsidiary_id = %s::int)
    ORDER BY a.work_date, s.uniqueId, e.id, a.occurred_at, a.id
"""

_ABSENCES = """
    SELECT a.work_date, a.reason, e.id, e.name, s.uniqueId, s.name, r.uniqueId, r.name
    FROM AssistanceRecord a
    JOIN Employee e ON e.id = a.employee_id
    JOIN Subsidiary s ON s.uniqueId = e.subsidiary_id
    LEFT JOIN Room r ON r.uniqueId = a.room_id
    WHERE a.status = 'ABSENT' AND a.work_date BETWEEN %s AND %s
      AND (%s::int IS NULL OR e.subsidiary_id = %s::int)
    ORDER BY a.work_date, s.uniqueId, e.id, a.id
"""

_INCIDENTS = """
    SELECT i.id, i.occurred_at, s.uniqueId, s.name, t.name, i.description,
           e.id, e.name, rb.name
    FROM Incident i
    JOIN Subsidiary s ON s.uniqueId = i.subsidiary_id
    JOIN IncidentType t ON t.id = i.type
    JOIN RecordMetadata m ON m.id = i.record_meta_id
    JOIN Employee rb ON rb.id = m.created_by
    JOIN EmployeeIncident ei ON ei.incidentId = i.id
    JOIN Employee e ON e.id = ei.employeeId
    WHERE (i.occurred_at AT TIME ZONE s.timezone)::date BETWEEN %s AND %s
      AND (%s::int IS NULL OR i.subsidiary_id = %s::int)
    ORDER BY i.occurred_at, i.id, ei.id
"""

_PERSONNEL_CHANGES = """
    SELECT c.id, c.effective_date, c.change_type::text, e.id, e.name,
           fs.uniqueId, fs.name, ts.uniqueId, ts.name,
           fr.name, tr.name, cb.name, c.changed_at
    FROM EmployeeChange c
    JOIN Employee e ON e.id = c.employee_id
    LEFT JOIN Subsidiary fs ON fs.uniqueId = c.from_subsidiary_id
    LEFT JOIN Subsidiary ts ON ts.uniqueId = c.to_subsidiary_id
    LEFT JOIN Role fr ON fr.id = c.from_role_id
    LEFT JOIN Role tr ON tr.id = c.to_role_id
    LEFT JOIN Employee cb ON cb.id = c.changed_by
    WHERE c.effective_date BETWEEN %s AND %s
      AND (%s::int IS NULL
           OR c.from_subsidiary_id = %s::int OR c.to_subsidiary_id = %s::int)
    ORDER BY c.effective_date, c.id
"""


# Three grouped subqueries, one per source, merged by day. Present counts distinct
# employees, so a repeated record cannot count one person twice.
_DAILY_COUNTS = """
    WITH attendance AS (
        SELECT a.work_date AS day,
               count(DISTINCT a.employee_id) FILTER (WHERE a.status IN ('ON_TIME', 'LATE')) AS present,
               count(*) FILTER (WHERE a.status = 'ABSENT') AS absences
        FROM AssistanceRecord a
        JOIN Employee e ON e.id = a.employee_id
        WHERE a.work_date BETWEEN %(date_from)s AND %(date_to)s
          AND (%(site)s::int IS NULL OR e.subsidiary_id = %(site)s::int)
        GROUP BY a.work_date
    ), hired AS (
        SELECT e.hired_at AS day, count(*) AS total
        FROM Employee e
        WHERE e.hired_at BETWEEN %(date_from)s AND %(date_to)s
          AND (%(site)s::int IS NULL OR e.subsidiary_id = %(site)s::int)
        GROUP BY e.hired_at
    ), terminated AS (
        SELECT e.terminated_at AS day, count(*) AS total
        FROM Employee e
        WHERE e.terminated_at BETWEEN %(date_from)s AND %(date_to)s
          AND (%(site)s::int IS NULL OR e.subsidiary_id = %(site)s::int)
        GROUP BY e.terminated_at
    )
    SELECT d.day,
           COALESCE(a.present, 0), COALESCE(a.absences, 0),
           COALESCE(h.total, 0), COALESCE(t.total, 0)
    FROM (SELECT day FROM attendance UNION SELECT day FROM hired
          UNION SELECT day FROM terminated) d
    LEFT JOIN attendance a ON a.day = d.day
    LEFT JOIN hired h ON h.day = d.day
    LEFT JOIN terminated t ON t.day = d.day
    ORDER BY d.day
"""
class PostgresReportQuery(ReportQuery):
    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def turnover(self, scope: Scope, date_from: date, date_to: date) -> list[TurnoverCounts]:
        params = (date_from, date_to, scope.subsidiary_id, scope.subsidiary_id)
        with self._pool.connection() as conn:
            rows = conn.execute(_TURNOVER, params).fetchall()
        return [TurnoverCounts(*row) for row in rows]

    def attendance(
        self, scope: Scope, date_from: date, date_to: date
    ) -> Iterator[AttendanceReportRow]:
        params = (date_from, date_to, scope.subsidiary_id, scope.subsidiary_id)
        return self._stream("report_attendance", _ATTENDANCE, params, AttendanceReportRow)

    def absences(
        self, scope: Scope, date_from: date, date_to: date
    ) -> Iterator[AbsenceReportRow]:
        params = (date_from, date_to, scope.subsidiary_id, scope.subsidiary_id)
        return self._stream("report_absences", _ABSENCES, params, AbsenceReportRow)

    def incidents(
        self, scope: Scope, date_from: date, date_to: date
    ) -> Iterator[IncidentReportRow]:
        params = (date_from, date_to, scope.subsidiary_id, scope.subsidiary_id)
        return self._stream("report_incidents", _INCIDENTS, params, IncidentReportRow)

    def personnel_changes(
        self, scope: Scope, date_from: date, date_to: date
    ) -> Iterator[PersonnelChangeReportRow]:
        site = scope.subsidiary_id
        params = (date_from, date_to, site, site, site)
        return self._stream(
            "report_personnel_changes", _PERSONNEL_CHANGES, params, PersonnelChangeReportRow
        )

    def daily_counts(
        self, scope: Scope, date_from: date, date_to: date
    ) -> list[DailyReportRow]:
        params = {"date_from": date_from, "date_to": date_to, "site": scope.subsidiary_id}
        with self._pool.connection() as conn:
            rows = conn.execute(_DAILY_COUNTS, params).fetchall()
        return [DailyReportRow(*row) for row in rows]
    def _stream(
        self, name: str, sql: str, params: tuple, build: Callable[..., T]
    ) -> Iterator[T]:
        """Read through a named (server-side) cursor so only `_ITERSIZE` rows are in
        memory at a time. The connection goes back to the pool when the iterator is
        exhausted, closed or garbage collected."""
        with self._pool.connection() as conn:
            with conn.cursor(name=name) as cursor:
                cursor.itersize = _ITERSIZE
                cursor.execute(sql, params)
                for row in cursor:
                    yield build(*row)
