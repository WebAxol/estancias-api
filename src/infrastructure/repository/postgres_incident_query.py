from psycopg_pool import ConnectionPool

from src.domain.models.incident_view import IncidentFilter, IncidentView
from src.domain.models.paging import Page, PageResult
from src.domain.ports.incident_query import IncidentQuery
from src.infrastructure.repository.postgres_employee_repository import (
    EMPLOYEE_COLUMNS,
    to_employee_view,
)
from src.infrastructure.repository.postgres_incident_repository import (
    INCIDENT_COLUMNS,
    N_INCIDENT_COLUMNS,
    to_incident,
)

# The CTE filters once. The outer query adds the total and one page, and still
# returns a row (with NULL columns) when the page is empty, so the total is never lost.
_LIST = f"""
    WITH filtered AS (
        SELECT {INCIDENT_COLUMNS}, t.name AS type_name, rb.name AS registered_by_name,
               i.id AS sort_id
        FROM Incident i
        JOIN RecordMetadata m ON m.id = i.record_meta_id
        JOIN IncidentType t ON t.id = i.type
        JOIN Employee rb ON rb.id = m.created_by
        JOIN Subsidiary s ON s.uniqueId = i.subsidiary_id
        WHERE (%s::int IS NULL OR i.subsidiary_id = %s::int)
          AND (%s::int IS NULL OR i.subsidiary_id = %s::int)
          AND (%s::int IS NULL OR m.created_by = %s::int)
          AND (%s::int IS NULL OR i.type = %s::int)
          AND (%s::int IS NULL OR EXISTS (
                SELECT 1 FROM EmployeeIncident x
                WHERE x.incidentId = i.id AND x.employeeId = %s::int))
          AND (%s::date IS NULL
               OR (i.occurred_at AT TIME ZONE s.timezone)::date >= %s::date)
          AND (%s::date IS NULL
               OR (i.occurred_at AT TIME ZONE s.timezone)::date <= %s::date)
    )
    SELECT (SELECT count(*) FROM filtered) AS total, p.*
    FROM (SELECT 1) one
    LEFT JOIN (
        SELECT * FROM filtered
        ORDER BY occurred_at DESC, sort_id DESC
        LIMIT %s OFFSET %s
    ) p ON true
"""


_EMPLOYEES = f"""
    SELECT {EMPLOYEE_COLUMNS}, r.name, ra.alias, pt.name
    FROM Employee e
    JOIN Role r ON r.id = e.roleId
    JOIN PersonnelType pt ON pt.id = e.personnel_type_id
    LEFT JOIN RoleAlias ra ON ra.subsidiary_id = e.subsidiary_id AND ra.role_id = e.roleId
    WHERE e.id = ANY(%s)
"""
def _twice(value):
    return (value, value)


class PostgresIncidentQuery(IncidentQuery):
    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def list(self, filter: IncidentFilter, page: Page) -> PageResult[IncidentView]:
        params = (
            *_twice(filter.scope.subsidiary_id),
            *_twice(filter.subsidiary_id),
            *_twice(filter.registered_by),
            *_twice(filter.incident_type_id),
            *_twice(filter.employee_id),
            *_twice(filter.date_from),
            *_twice(filter.date_to),
            page.limit, page.offset,
        )
        with self._pool.connection() as conn:
            rows = conn.execute(_LIST, params).fetchall()
            total = rows[0][0]
            n = N_INCIDENT_COLUMNS
            page_rows = [r for r in rows if r[1] is not None]
            incidents = [to_incident(r[1:1 + n]) for r in page_rows]
            ids = sorted({i for inc in incidents for i in inc.employee_ids})
            people = {}
            if ids:
                for er in conn.execute(_EMPLOYEES, (ids,)).fetchall():
                    view = to_employee_view(er)
                    people[view.employee.id] = view
        items = tuple(
            IncidentView(
                incident=inc,
                incident_type_name=r[1 + n],
                registered_by_name=r[2 + n],
                employees=tuple(
                    people[i] for i in inc.employee_ids if i in people
                ),
            )
            for inc, r in zip(incidents, page_rows)
        )
        return PageResult(items=items, total=total, page=page)
