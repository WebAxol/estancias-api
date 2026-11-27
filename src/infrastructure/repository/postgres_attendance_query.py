from datetime import date

from psycopg_pool import ConnectionPool

from src.domain.models.access import Scope
from src.domain.models.attendance_view import (
    AttendanceHistoryFilter,
    AttendanceView,
    EmployeeSheetRow,
    RoomSheet,
)
from src.domain.models.coverage import RoomCoverage, SiteCoverage
from src.domain.models.attendance_entry import AttendanceStatus
from src.domain.models.paging import Page, PageResult
from src.domain.models.subsidiary import Room
from src.domain.ports.attendance_query import AttendanceQuery
from src.infrastructure.repository.postgres_attendance_repository import (
    ATTENDANCE_COLUMNS,
    to_attendance,
)
from src.infrastructure.repository.postgres_employee_repository import (
    EMPLOYEE_COLUMNS,
    to_employee_view,
)

_N_EMPLOYEE = 15  # columns of an employee view row
_N_ENTRY = 15  # columns of an entry row

# The work date of a site: the requested one, or today in the site's time zone.
_WORK_DATE = "COALESCE(%s::date, (now() AT TIME ZONE s.timezone)::date)"

_DAY_SHEET = f"""
    SELECT r.uniqueId, r.subsidiary_id, r.name, r.required_personal, d.work_date,
           {EMPLOYEE_COLUMNS}, ro.name, ra.alias, pt.name,
           {ATTENDANCE_COLUMNS}
    FROM Room r
    JOIN Subsidiary s ON s.uniqueId = r.subsidiary_id
    CROSS JOIN LATERAL (SELECT {_WORK_DATE} AS work_date) d
    LEFT JOIN Employee e ON e.room_id = r.uniqueId AND e.terminated_at IS NULL
    LEFT JOIN Role ro ON ro.id = e.roleId
    LEFT JOIN PersonnelType pt ON pt.id = e.personnel_type_id
    LEFT JOIN RoleAlias ra ON ra.subsidiary_id = e.subsidiary_id AND ra.role_id = e.roleId
    LEFT JOIN AssistanceRecord a ON a.employee_id = e.id AND a.work_date = d.work_date
    LEFT JOIN RecordMetadata m ON m.id = a.record_meta_id
    WHERE r.uniqueId > 0 AND s.uniqueId > 0
      AND (%s::int IS NULL OR s.uniqueId = %s::int)
      AND (%s::int IS NULL OR r.uniqueId = %s::int)
    ORDER BY r.uniqueId, e.id, a.occurred_at, a.id
"""

_COVERAGE = f"""
    SELECT s.uniqueId, s.name, d.work_date, r.uniqueId, r.required_personal,
           COALESCE(emp.assigned, 0), COALESCE(att.absent, 0), COALESCE(att.present, 0)
    FROM Subsidiary s
    CROSS JOIN LATERAL (SELECT {_WORK_DATE} AS work_date) d
    LEFT JOIN Room r ON r.subsidiary_id = s.uniqueId AND r.uniqueId > 0
    LEFT JOIN LATERAL (
        SELECT count(*) AS assigned
        FROM Employee e
        WHERE e.room_id = r.uniqueId AND e.terminated_at IS NULL
    ) emp ON true
    LEFT JOIN LATERAL (
        SELECT count(*) FILTER (WHERE a.status = 'ABSENT') AS absent,
               count(*) FILTER (WHERE a.status IN ('ON_TIME', 'LATE')) AS present
        FROM AssistanceRecord a
        JOIN Employee e ON e.id = a.employee_id
        WHERE e.room_id = r.uniqueId AND e.terminated_at IS NULL
          AND a.work_date = d.work_date
    ) att ON true
    WHERE s.uniqueId > 0
      AND (%s::int IS NULL OR s.uniqueId = %s::int)
      AND (%s::int IS NULL OR r.uniqueId = %s::int)
    ORDER BY s.uniqueId, r.uniqueId
"""

# The CTE filters once. The outer query adds the total and one page, and still
# returns a row (with NULL columns) when the page is empty, so the total is never lost.
_HISTORY = f"""
    WITH filtered AS (
        SELECT {ATTENDANCE_COLUMNS}, e.name AS employee_name, rb.name AS registered_by_name,
               a.id AS sort_id
        FROM AssistanceRecord a
        JOIN RecordMetadata m ON m.id = a.record_meta_id
        JOIN Employee e ON e.id = a.employee_id
        JOIN Employee rb ON rb.id = m.created_by
        WHERE a.work_date BETWEEN %s AND %s
          AND (%s::int IS NULL OR e.subsidiary_id = %s::int)
          AND (%s::int IS NULL OR a.room_id = %s::int)
          AND (%s::int IS NULL OR a.room_id = %s::int)
          AND (%s::int IS NULL OR a.employee_id = %s::int)
          AND (%s::text IS NULL OR a.status::text = %s::text)
    )
    SELECT (SELECT count(*) FROM filtered) AS total, p.*
    FROM (SELECT 1) one
    LEFT JOIN (
        SELECT * FROM filtered
        ORDER BY work_date DESC, occurred_at DESC, sort_id DESC
        LIMIT %s OFFSET %s
    ) p ON true
"""


def _twice(value):
    return (value, value)


class PostgresAttendanceQuery(AttendanceQuery):
    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def day_sheet(self, scope: Scope, work_date: date | None) -> list[RoomSheet]:
        params = (
            work_date, *_twice(scope.subsidiary_id), *_twice(scope.room_id),
        )
        with self._pool.connection() as conn:
            rows = conn.execute(_DAY_SHEET, params).fetchall()
        return _group_sheets(rows)

    def history(
        self, filter: AttendanceHistoryFilter, page: Page
    ) -> PageResult[AttendanceView]:
        status = filter.status.value if filter.status is not None else None
        params = (
            filter.date_from, filter.date_to,
            *_twice(filter.scope.subsidiary_id),
            *_twice(filter.scope.room_id),
            *_twice(filter.room_id),
            *_twice(filter.employee_id),
            *_twice(status),
            page.limit, page.offset,
        )
        with self._pool.connection() as conn:
            rows = conn.execute(_HISTORY, params).fetchall()
        total = rows[0][0]
        items = tuple(
            AttendanceView(
                entry=to_attendance(r[1:1 + _N_ENTRY]),
                employee_name=r[1 + _N_ENTRY],
                registered_by_name=r[2 + _N_ENTRY],
            )
            for r in rows
            if r[1] is not None
        )
        return PageResult(items=items, total=total, page=page)

    def coverage(self, scope: Scope, work_date: date | None) -> list[SiteCoverage]:
        params = (
            work_date, *_twice(scope.subsidiary_id), *_twice(scope.room_id),
        )
        with self._pool.connection() as conn:
            rows = conn.execute(_COVERAGE, params).fetchall()
        sites: dict[int, tuple[str, date, list[RoomCoverage]]] = {}
        for site_id, name, day, room_id, required, assigned, absent, present in rows:
            _, _, rooms = sites.setdefault(site_id, (name, day, []))
            if room_id is not None:
                rooms.append(RoomCoverage(required, assigned, absent, present))
        return [
            SiteCoverage(site_id, name, tuple(rooms), day)
            for site_id, (name, day, rooms) in sites.items()
        ]


def _group_sheets(rows: list[tuple]) -> list[RoomSheet]:
    """Fold the flat room x employee x entry rows into room sheets."""
    sheets: dict[int, tuple[Room, date, dict[int, tuple]]] = {}
    for row in rows:
        room_id, site_id, room_name, required, day = row[:5]
        _, _, employees = sheets.setdefault(
            room_id, (Room(room_id, site_id, room_name, required), day, {})
        )
        employee_part = row[5:5 + _N_EMPLOYEE]
        if employee_part[0] is None:
            continue
        view, entries = employees.setdefault(
            employee_part[0], (to_employee_view(employee_part), [])
        )
        entry_part = row[5 + _N_EMPLOYEE:]
        if entry_part[0] is not None:
            entries.append(to_attendance(entry_part))
    result = []
    for room, day, employees in sheets.values():
        rows_ = tuple(EmployeeSheetRow(v, tuple(e)) for v, e in employees.values())
        entries = [a for r in rows_ for a in r.attendances]
        coverage = RoomCoverage(
            required=room.required_personal,
            assigned=len(rows_),
            absent=sum(1 for a in entries if a.status is AttendanceStatus.ABSENT),
            present=sum(
                1 for a in entries
                if a.status in (AttendanceStatus.ON_TIME, AttendanceStatus.LATE)
            ),
        )
        result.append(RoomSheet(room, day, rows_, coverage))
    return result
