import copy
from threading import Lock

from src.domain.models.employee import Employee
from src.domain.models.employee_view import EmployeeSessionState
from src.domain.ports.employee_repository import EmployeeRepository


class MemoryEmployeeRepository(EmployeeRepository):
    """Process-local storage. Data is lost on restart."""

    def __init__(self) -> None:
        self._by_id: dict[int, Employee] = {}
        self._next_id = 1
        self._lock = Lock()

    def find_by_email(self, email: str) -> Employee | None:
        with self._lock:
            found = next((e for e in self._by_id.values() if e.email == email), None)
            return copy.copy(found) if found else None

    def find_by_id(self, employee_id: int) -> Employee | None:
        with self._lock:
            found = self._by_id.get(employee_id)
            return copy.copy(found) if found else None

    def save(self, employee: Employee) -> Employee:
        with self._lock:
            stored = copy.copy(employee)
            stored.id = self._next_id
            self._next_id += 1
            self._by_id[stored.id] = stored
            return copy.copy(stored)

    def list_by_subsidiary(self, subsidiary_id: int) -> list[Employee]:
        with self._lock:
            return [
                copy.copy(e)
                for e in self._by_id.values()
                if e.subsidiary_id == subsidiary_id
            ]

    def list_by_room(self, room_id: int) -> list[Employee]:
        with self._lock:
            return [
                copy.copy(e) for e in self._by_id.values() if e.room_id == room_id
            ]

    def find_session_state(self, employee_id: int) -> EmployeeSessionState | None:
        with self._lock:
            found = self._by_id.get(employee_id)
            if found is None:
                return None
            return EmployeeSessionState(
                room_id=found.room_id,
                subsidiary_id=found.subsidiary_id,
                terminated_at=None,
                last_change_at=None,
            )
