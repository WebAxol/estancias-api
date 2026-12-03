from psycopg_pool import ConnectionPool

from src.domain.models.manager_summary import ManagerSummary
from src.domain.ports.manager_query import ManagerQueryPort

# One row per subsidiary: the active Manager with the lowest employee id.
_FIND_MANAGERS = """
    SELECT DISTINCT ON (e.subsidiary_id)
           e.subsidiary_id, e.id, e.name, e.email
    FROM Employee e
    JOIN Role r ON r.id = e.roleId
    WHERE r.name = 'Manager'
      AND e.terminated_at IS NULL
      AND e.subsidiary_id = ANY(%s)
    ORDER BY e.subsidiary_id, e.id
"""


class PostgresManagerQuery(ManagerQueryPort):
    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def find_managers(self, subsidiary_ids: list[int]) -> dict[int, ManagerSummary]:
        if not subsidiary_ids:
            return {}
        with self._pool.connection() as conn:
            rows = conn.execute(_FIND_MANAGERS, (list(subsidiary_ids),)).fetchall()
        return {
            row[0]: ManagerSummary(id=row[1], name=row[2], email=row[3])
            for row in rows
        }
