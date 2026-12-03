from datetime import datetime, timezone

import psycopg
from psycopg_pool import ConnectionPool

from src.domain.ports.denied_permission_repository import DeniedPermissionRepository
from src.infrastructure.repository.pg_errors import translate


class PostgresDeniedPermissionRepository(DeniedPermissionRepository):
    """Stores each Deny_Override as an EmployeeDeniedPermission row backed by a
    RecordMetadata row, following the shape of PostgresEmployeeCapacitationRepository.

    `replace` is read-then-diff: it reads the employee's current Denied_Set, computes
    the rows to delete and the rows to insert, and writes both plus one EmployeeChange
    row in a single transaction. A Postgres advisory lock scoped to the employee id
    serializes concurrent `replace` calls for the same employee so they apply one
    after the other (requirement 5.10) instead of racing on the read-then-diff.
    """

    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def denied_for(self, employee_id: int) -> frozenset[str]:
        with self._pool.connection() as conn:
            rows = conn.execute(_SELECT_NAMES + " WHERE d.employee_id = %s", (employee_id,)).fetchall()
        return frozenset(name for (name,) in rows)

    def denied_for_many(self, employee_ids: list[int]) -> dict[int, frozenset[str]]:
        if not employee_ids:
            return {}
        with self._pool.connection() as conn:
            rows = conn.execute(
                "SELECT d.employee_id, p.name "
                "FROM EmployeeDeniedPermission d "
                "JOIN Permission p ON p.uniqueId = d.permission_id "
                "WHERE d.employee_id = ANY(%s)",
                (list(employee_ids),),
            ).fetchall()
        result: dict[int, set[str]] = {}
        for employee_id, name in rows:
            result.setdefault(employee_id, set()).add(name)
        return {employee_id: frozenset(names) for employee_id, names in result.items()}

    def replace(
        self, employee_id: int, permission_names: frozenset[str], actor_id: int
    ) -> None:
        try:
            with self._pool.connection() as conn:
                # Serializes concurrent replace() calls for the same employee so they
                # apply one after the other, rather than racing on the read below.
                conn.execute("SELECT pg_advisory_xact_lock(%s)", (employee_id,))

                current = conn.execute(
                    "SELECT p.uniqueId, p.name, d.record_meta_id "
                    "FROM EmployeeDeniedPermission d "
                    "JOIN Permission p ON p.uniqueId = d.permission_id "
                    "WHERE d.employee_id = %s",
                    (employee_id,),
                ).fetchall()
                current_by_name = {name: (perm_id, meta_id) for perm_id, name, meta_id in current}
                current_names = frozenset(current_by_name.keys())

                if current_names == permission_names:
                    return

                to_remove = current_names - permission_names
                to_add = permission_names - current_names

                if to_remove:
                    perm_ids = [current_by_name[name][0] for name in to_remove]
                    meta_ids = [current_by_name[name][1] for name in to_remove]
                    conn.execute(
                        "DELETE FROM EmployeeDeniedPermission "
                        "WHERE employee_id = %s AND permission_id = ANY(%s)",
                        (employee_id, perm_ids),
                    )
                    conn.execute(
                        "DELETE FROM RecordMetadata WHERE id = ANY(%s)", (meta_ids,)
                    )

                if to_add:
                    added = conn.execute(
                        "SELECT uniqueId, name FROM Permission WHERE name = ANY(%s)",
                        (list(to_add),),
                    ).fetchall()
                    perm_id_by_name = {name: perm_id for perm_id, name in added}
                    now = _to_naive_utc(datetime.now(timezone.utc))
                    for name in to_add:
                        meta_id = conn.execute(
                            """
                            INSERT INTO RecordMetadata
                                (created_by, lastly_updated_by, created_at, lastly_updated_at, active)
                            VALUES (%s, %s, %s, %s, %s)
                            RETURNING id
                            """,
                            (actor_id, actor_id, now, now, True),
                        ).fetchone()[0]
                        conn.execute(
                            """
                            INSERT INTO EmployeeDeniedPermission
                                (employee_id, permission_id, record_meta_id)
                            VALUES (%s, %s, %s)
                            """,
                            (employee_id, perm_id_by_name[name], meta_id),
                        )

                conn.execute(
                    """
                    INSERT INTO EmployeeChange (employee_id, change_type, effective_date, changed_by)
                    VALUES (%s, 'PERMISSIONS_OVERRIDDEN', CURRENT_DATE, %s)
                    """,
                    (employee_id, actor_id),
                )
        except psycopg.errors.IntegrityError as exc:
            raise translate(exc) from exc


def _to_naive_utc(value: datetime) -> datetime:
    return value.astimezone(timezone.utc).replace(tzinfo=None)


_SELECT_NAMES = """
    SELECT p.name
    FROM EmployeeDeniedPermission d
    JOIN Permission p ON p.uniqueId = d.permission_id
"""
