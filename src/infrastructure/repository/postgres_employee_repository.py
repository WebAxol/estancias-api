from psycopg import errors
from psycopg_pool import ConnectionPool

from src.application.errors import EmailAlreadyRegisteredError
from src.domain.models.employee import Employee
from src.domain.models.employee_view import EmployeeSessionState
from src.domain.ports.employee_repository import EmployeeRepository

# The database stores "no room" as the Null room (id 0, see 003-seed-null-defaults.sql).
# The domain models it as None.
_NO_ROOM = 0

_SELECT = """
    SELECT id, subsidiary_id, room_id, roleId, schedule_id, name, email, password_hash
    FROM Employee
"""


class PostgresEmployeeRepository(EmployeeRepository):
    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def find_by_email(self, email: str) -> Employee | None:
        return self._find_one(f"{_SELECT} WHERE email = %s", (email,))

    def find_by_id(self, employee_id: int) -> Employee | None:
        return self._find_one(f"{_SELECT} WHERE id = %s", (employee_id,))

    def save(self, employee: Employee) -> Employee:
        room_id = _NO_ROOM if employee.room_id is None else employee.room_id
        try:
            with self._pool.connection() as conn:
                row = conn.execute(
                    """
                    INSERT INTO Employee
                        (subsidiary_id, room_id, roleId, schedule_id, name, email, password_hash)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    RETURNING id
                    """,
                    (
                        employee.subsidiary_id,
                        room_id,
                        employee.role_id,
                        employee.schedule_id,
                        employee.name,
                        employee.email,
                        employee.password_hash,
                    ),
                ).fetchone()
        except errors.UniqueViolation as exc:
            # Lost a race with a concurrent registration of the same email.
            raise EmailAlreadyRegisteredError("email is already registered") from exc
        return Employee(
            id=row[0],
            subsidiary_id=employee.subsidiary_id,
            room_id=employee.room_id,
            role_id=employee.role_id,
            schedule_id=employee.schedule_id,
            name=employee.name,
            email=employee.email,
            password_hash=employee.password_hash,
        )

    def list_by_subsidiary(self, subsidiary_id: int) -> list[Employee]:
        return self._find_many(
            f"{_SELECT} WHERE subsidiary_id = %s ORDER BY id", (subsidiary_id,)
        )

    def list_by_room(self, room_id: int) -> list[Employee]:
        return self._find_many(f"{_SELECT} WHERE room_id = %s ORDER BY id", (room_id,))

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


def _to_employee(row: tuple) -> Employee:
    id_, subsidiary_id, room_id, role_id, schedule_id, name, email, password_hash = row
    return Employee(
        id=id_,
        subsidiary_id=subsidiary_id,
        room_id=None if room_id in (None, _NO_ROOM) else room_id,
        role_id=role_id,
        schedule_id=schedule_id,
        name=name,
        email=email,
        password_hash=password_hash,
    )
