from src.infrastructure.repository.memory_employee_capacitation_repository import (
    MemoryEmployeeCapacitationRepository,
)
from tests.application.capacitation.assign.test_assign_usecase import make_assignment
from tests.fakes import NOW


def test_save_assigns_sequential_ids():
    repo = MemoryEmployeeCapacitationRepository()
    first = repo.save(make_assignment())
    second = repo.save(make_assignment(employee_id=12))
    assert (first.id, second.id) == (1, 2)


def test_find_pending_ignores_completed_and_other_pairs():
    repo = MemoryEmployeeCapacitationRepository()
    repo.save(make_assignment(is_pending=False, accredited_at=NOW))
    repo.save(make_assignment(employee_id=12))
    assert repo.find_pending(11, 3) is None
    saved = repo.save(make_assignment())
    assert repo.find_pending(11, 3) == saved
