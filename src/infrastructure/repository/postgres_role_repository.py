from psycopg_pool import ConnectionPool

from src.domain.models.role import Role
from src.domain.models.role_name import RoleName
from src.domain.ports.role_repository import RoleRepository

_ROLE_NAMES = {name.value: name for name in RoleName}


class PostgresRoleRepository(RoleRepository):
    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def find_by_id(self, role_id: int) -> Role | None:
        with self._pool.connection() as conn:
            row = conn.execute(
                "SELECT id, name, description FROM Role WHERE id = %s", (role_id,)
            ).fetchone()
        if row is None or row[1] not in _ROLE_NAMES:
            return None
        return Role(id=row[0], name=_ROLE_NAMES[row[1]], description=row[2])

    def permissions_for(self, role_id: int) -> frozenset[str]:
        with self._pool.connection() as conn:
            rows = conn.execute(
                """
                SELECT p.name
                FROM RolePermission rp
                JOIN Permission p ON p.uniqueId = rp.permission_id
                WHERE rp.role_id = %s
                """,
                (role_id,),
            ).fetchall()
        return frozenset(row[0] for row in rows)

    def overridable_permissions_for(self, role_id: int) -> frozenset[str]:
        with self._pool.connection() as conn:
            rows = conn.execute(
                """
                SELECT p.name
                FROM RolePermission rp
                JOIN Permission p ON p.uniqueId = rp.permission_id
                WHERE rp.role_id = %s AND rp.overridable
                """,
                (role_id,),
            ).fetchall()
        return frozenset(row[0] for row in rows)
