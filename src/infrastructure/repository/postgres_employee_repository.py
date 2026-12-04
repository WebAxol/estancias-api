from dataclasses import replace

import psycopg
from psycopg_pool import ConnectionPool

from src.domain.models.employee import Employee
from src.domain.models.employee_view import (
    EmployeeFilter,
    EmployeeSessionState,
    EmployeeView,
)
from src.domain.models.paging import Page, PageResult
from src.domain.models.role_name import RoleName
from src.domain.ports.employee_repository import EmployeeRepository
from src.infrastructure.repository.pg_errors import translate

# The database stores "no room" as the Null room (id 0, see 003-seed-null-defaults.sql).
# The domain models it as None.
_NO_ROOM = 0

EMPLOYEE_COLUMNS = """
    e.id, e.subsidiary_id, e.room_id, e.roleId, e.schedule_id, e.name, e.email,
    e.password_hash, e.personnel_type_id, e.hired_at, e.terminated_at,
    e.termination_reason
"""
_SELECT = f"SELECT {EMPLOYEE_COLUMNS} FROM Employee e"
_VIEW_SELECT = f"""
    SELECT {EMPLOYEE_COLUMNS}, r.name, ra.alias, pt.name
    FROM Employee e
    JOIN Role r ON r.id = e.roleId
    JOIN PersonnelType pt ON pt.id = e.personnel_type_id
    LEFT JOIN RoleAlias ra ON ra.subsidiary_id = e.subsidiary_id AND ra.role_id = e.roleId
"""


class PostgresEmployeeRepository(EmployeeRepository):
    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def find_by_email(self, email: str) -> Employee | None:
        return self._find_one(f"{_SELECT} WHERE lower(e.email) = lower(%s)", (email,))

    def find_by_id(self, employee_id: int) -> Employee | None:
        return self._find_one(f"{_SELECT} WHERE e.id = %s", (employee_id,))

    def save(self, employee: Employee, actor_id: int | None) -> Employee:
        room_id = _NO_ROOM if employee.room_id is None else employee.room_id
        try:
            with self._pool.connection() as conn:
                _set_actor(conn, actor_id)
                row = conn.execute(
                    """
                    INSERT INTO Employee
                        (subsidiary_id, room_id, roleId, schedule_id, name, email,
                         password_hash, personnel_type_id, hired_at,
                         terminated_at, termination_reason)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s,
                            COALESCE(%s, CURRENT_DATE), %s, %s)
                    RETURNING id, hired_at
                    """,
                    (
                        employee.subsidiary_id,
                        room_id,
                        employee.role_id,
                        employee.schedule_id,
                        employee.name,
                        employee.email,
                        employee.password_hash,
                        employee.personnel_type_id,
                        employee.hired_at,
                        employee.terminated_at,
                        employee.termination_reason,
                    ),
                ).fetchone()
        except psycopg.errors.IntegrityError as exc:
            raise translate(exc) from exc
        return replace(employee, id=row[0], hired_at=row[1])

    def update(self, employee: Employee, actor_id: int | None) -> None:
        room_id = _NO_ROOM if employee.room_id is None else employee.room_id
        try:
            with self._pool.connection() as conn:
                _set_actor(conn, actor_id)
                conn.execute(
                    """
                    UPDATE Employee
                    SET subsidiary_id = %s, room_id = %s, roleId = %s, schedule_id = %s,
                        name = %s, email = %s, personnel_type_id = %s,
                        terminated_at = %s, termination_reason = %s
                    WHERE id = %s
                    """,
                    (
                        employee.subsidiary_id,
                        room_id,
                        employee.role_id,
                        employee.schedule_id,
                        employee.name,
                        employee.email,
                        employee.personnel_type_id,
                        employee.terminated_at,
                        employee.termination_reason,
                        employee.id,
                    ),
                )
        except psycopg.errors.IntegrityError as exc:
            raise translate(exc) from exc

    def find_view(self, employee_id: int) -> EmployeeView | None:
        with self._pool.connection() as conn:
            row = conn.execute(f"{_VIEW_SELECT} WHERE e.id = %s", (employee_id,)).fetchone()
        return to_employee_view(row) if row else None

    def list_by_ids(self, employee_ids: list[int]) -> list[Employee]:
        if not employee_ids:
            return []
        return self._find_many(
            f"{_SELECT} WHERE e.id = ANY(%s) ORDER BY e.id", (list(employee_ids),)
        )

    def list_views(
        self, filter: EmployeeFilter, page: Page
    ) -> PageResult[EmployeeView]:
        conditions: list[str] = []
        params: list = []
        if filter.scope.subsidiary_id is not None:
            conditions.append("e.subsidiary_id = %s")
            params.append(filter.scope.subsidiary_id)
        room_id = filter.scope.room_id if filter.scope.room_id is not None else filter.room_id
        for column, value in (
            ("e.room_id", room_id),
            ("e.personnel_type_id", filter.personnel_type_id),
            ("e.roleId", filter.role_id),
        ):
            if value is not None:
                conditions.append(f"{column} = %s")
                params.append(value)
        if filter.active is True:
            conditions.append("e.terminated_at IS NULL")
        elif filter.active is False:
            conditions.append("e.terminated_at IS NOT NULL")
        where = f" WHERE {' AND '.join(conditions)}" if conditions else ""
        with self._pool.connection() as conn:
            total = conn.execute(
                f"SELECT count(*) FROM Employee e{where}", params
            ).fetchone()[0]
            rows = conn.execute(
                f"{_VIEW_SELECT}{where} ORDER BY e.id LIMIT %s OFFSET %s",
                [*params, page.limit, page.offset],
            ).fetchall()
        return PageResult(items=tuple(to_employee_view(r) for r in rows), total=total, page=page)

    def list_by_subsidiary(self, subsidiary_id: int) -> list[Employee]:
        return self._find_many(
            f"{_SELECT} WHERE e.subsidiary_id = %s ORDER BY e.id", (subsidiary_id,)
        )

    def list_by_room(self, room_id: int) -> list[Employee]:
        return self._find_many(f"{_SELECT} WHERE e.room_id = %s ORDER BY e.id", (room_id,))

    def find_session_state(self, employee_id: int) -> EmployeeSessionState | None:
        with self._pool.connection() as conn:
            row = conn.execute(
                """
                SELECT e.room_id, e.subsidiary_id, e.terminated_at,
                       (SELECT max(c.changed_at) FROM EmployeeChange c
                        WHERE c.employee_id = e.id)
                FROM Employee e WHERE e.id = %s
                """,
                (employee_id,),
            ).fetchone()
        if row is None:
            return None
        room_id, subsidiary_id, terminated_at, last_change_at = row
        return EmployeeSessionState(
            room_id=None if room_id in (None, _NO_ROOM) else room_id,
            subsidiary_id=subsidiary_id,
            terminated_at=terminated_at,
            last_change_at=last_change_at,
        )

    def update_password(self, employee_id: int, password_hash: str) -> None:
        with self._pool.connection() as conn:
            conn.execute(
                "UPDATE Employee SET password_hash = %s WHERE id = %s",
                (password_hash, employee_id),
            )

    def _find_one(self, query: str, params: tuple) -> Employee | None:
        with self._pool.connection() as conn:
            row = conn.execute(query, params).fetchone()
        return _to_employee(row) if row else None

    def _find_many(self, query: str, params: tuple) -> list[Employee]:
        with self._pool.connection() as conn:
            rows = conn.execute(query, params).fetchall()
        return [_to_employee(r) for r in rows]


def _set_actor(conn, actor_id: int | None) -> None:
    """Name the acting employee for the EmployeeChange trigger, for this transaction only."""
    if actor_id is not None:
        conn.execute("SELECT set_config('app.actor_id', %s, true)", (str(actor_id),))


def _to_employee(row: tuple) -> Employee:
    (id_, subsidiary_id, room_id, role_id, schedule_id, name, email, password_hash,
     personnel_type_id, hired_at, terminated_at, termination_reason) = row[:12]
    return Employee(
        id=id_,
        subsidiary_id=subsidiary_id,
        room_id=None if room_id in (None, _NO_ROOM) else room_id,
        role_id=role_id,
        schedule_id=schedule_id,
        name=name,
        email=email,
        password_hash=password_hash,
        personnel_type_id=personnel_type_id,
        hired_at=hired_at,
        terminated_at=terminated_at,
        termination_reason=termination_reason,
    )


def to_employee_view(row: tuple) -> EmployeeView:
    role_name, role_alias, personnel_type_name = row[12:15]
    return EmployeeView(
        employee=_to_employee(row),
        role_name=RoleName(role_name),
        role_alias=role_alias,
        personnel_type_name=personnel_type_name,
    )
