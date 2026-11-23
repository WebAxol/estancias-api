from src.domain.models.capacitation import Capacitation
from src.domain.models.employee import RecordMetadata
from src.infrastructure.repository.memory_capacitation_repository import (
    MemoryCapacitationRepository,
)
from tests.fakes import NOW


def make_capacitation(name="Fire safety") -> Capacitation:
    meta = RecordMetadata(
        created_by=10, lastly_updated_by=10, created_at=NOW, lastly_updated_at=NOW
    )
    return Capacitation(name=name, description="Annual course", metadata=meta)


def test_save_assigns_sequential_ids():
    repo = MemoryCapacitationRepository()
    first = repo.save(make_capacitation("A"))
    second = repo.save(make_capacitation("B"))
    assert (first.id, second.id) == (1, 2)
    assert first.name == "A"


def test_list_all_returns_saved_items_in_order():
    repo = MemoryCapacitationRepository()
    assert repo.list_all() == []
    repo.save(make_capacitation("A"))
    repo.save(make_capacitation("B"))
    assert [c.name for c in repo.list_all()] == ["A", "B"]
