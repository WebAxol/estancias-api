from psycopg_pool import ConnectionPool
from src.domain.models.access import Scope
from src.domain.models.coordinator_summary import CoordinatorSummary
from src.domain.models.paging import Page, PageResult
from src.domain.ports.coordinator_query import CoordinatorQuery
from src.infrastructure.repository.postgres_employee_repository import (
    EMPLOYEE_COLUMNS,
    to_employee_view,
)
# One statement: the CTE filters the coordinators and counts their incidents once.
# The outer query adds the total and one page, and still returns a row (with NULL
# columns) when the page is empty, so the total is never lost.
_LIST = f"""
    WITH filtered AS (
        SELECT {EMPLOYEE_COLUMNS}, r.name AS role_name, ra.alias, pt.name AS type_name,
               (SELECT count(*)
                  FROM Incident i
                  JOIN RecordMetadata m ON m.id = i.record_meta_id
                 WHERE m.created_by = e.id) AS incident_count,
               (SELECT max(i.occurred_at)
                  FROM Incident i
                  JOIN RecordMetadata m ON m.id = i.record_meta_id
                 WHERE m.created_by = e.id) AS last_incident_at
        FROM Employee e
        JOIN Role r ON r.id = e.roleId
        JOIN PersonnelType pt ON pt.id = e.personnel_type_id
        LEFT JOIN RoleAlias ra
               ON ra.subsidiary_id = e.subsidiary_id AND ra.role_id = e.roleId
        WHERE r.name = 'Coordinator'
          AND e.terminated_at IS NULL
          AND (%s::int IS NULL OR e.subsidiary_id = %s::int)
    )
    SELECT (SELECT count(*) FROM filtered) AS total, p.*
    FROM (SELECT 1) one
    LEFT JOIN (
        SELECT * FROM filtered ORDER BY name, id LIMIT %s OFFSET %s
    ) p ON true
"""
class PostgresCoordinatorQuery(CoordinatorQuery):
    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool
    def list(self, scope: Scope, page: Page) -> PageResult[CoordinatorSummary]:
        params = (scope.subsidiary_id, scope.subsidiary_id, page.limit, page.offset)
        with self._pool.connection() as conn:
            rows = conn.execute(_LIST, params).fetchall()
        total = rows[0][0]
        items = tuple(
            CoordinatorSummary(
                employee=to_employee_view(r[1:16]),
                incident_count=r[16],
                last_incident_at=r[17],
            )
            for r in rows
            if r[1] is not None
        )
        return PageResult(items=items, total=total, page=page)
