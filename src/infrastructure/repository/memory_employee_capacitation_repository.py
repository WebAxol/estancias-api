from dataclasses import replace
from threading import Lock

from src.domain.models.employee_capacitation import EmployeeCapacitation
from src.domain.ports.employee_capacitation_repository import (
    EmployeeCapacitationRepository,
)


class MemoryEmployeeCapacitationRepository(EmployeeCapacitationRepository):
    """Process-local storage. Data is lost on restart."""

    def __init__(self) -> None:
        self._items: list[EmployeeCapacitation] = []
        self._next_id = 1
        self._lock = Lock()

    def find_pending(
        self, employee_id: int, capacitation_id: int
    ) -> EmployeeCapacitation | None:
        with self._lock:
            return next(
                (
                    a
                    for a in self._items
                    if a.employee_id == employee_id
                    and a.capacitation_id == capacitation_id
                    and a.is_pending
                ),
                None,
            )

    def save(self, assignment: EmployeeCapacitation) -> EmployeeCapacitation:
        with self._lock:
            stored = replace(assignment, id=self._next_id)
            self._next_id += 1
            self._items.append(stored)
            return stored
