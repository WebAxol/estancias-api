from src.domain.models.employee import Employee
from src.infrastructure.repository.memory_employee_repository import (
    MemoryEmployeeRepository,
)


def new_employee(email="a@x.com", subsidiary_id=1) -> Employee:
    return Employee(subsidiary_id=subsidiary_id, role_id=1, name="A", email=email, password_hash="h")


def test_save_assigns_incrementing_ids_and_finds_by_id_and_email():
    repo = MemoryEmployeeRepository()
    first = repo.save(new_employee("a@x.com"))
    second = repo.save(new_employee("b@x.com"))
    assert (first.id, second.id) == (1, 2)
    assert repo.find_by_id(2).email == "b@x.com"
    assert repo.find_by_email("a@x.com").id == 1
    assert repo.find_by_id(99) is None and repo.find_by_email("z@x.com") is None


def test_list_by_subsidiary_filters():
    repo = MemoryEmployeeRepository()
    repo.save(new_employee("a@x.com", 1))
    repo.save(new_employee("b@x.com", 2))
    assert [e.email for e in repo.list_by_subsidiary(2)] == ["b@x.com"]
    assert repo.list_by_subsidiary(3) == []


def test_returned_objects_are_copies():
    repo = MemoryEmployeeRepository()
    saved = repo.save(new_employee())
    saved.name = "Changed"
    assert repo.find_by_id(saved.id).name == "A"


def test_list_by_room_filters():
    repo = MemoryEmployeeRepository()
    in_room = new_employee("a@x.com")
    in_room.assign_room(5)
    repo.save(in_room)
    repo.save(new_employee("b@x.com"))
    assert [e.email for e in repo.list_by_room(5)] == ["a@x.com"]
    assert repo.list_by_room(6) == []


def test_find_session_state():
    from src.domain.models.employee import Employee
    from src.infrastructure.repository.memory_employee_repository import (
        MemoryEmployeeRepository,
    )

    repo = MemoryEmployeeRepository()
    saved = repo.save(Employee(subsidiary_id=1, role_id=1, name="A", email="a@x.com", password_hash="h", room_id=3))
    state = repo.find_session_state(saved.id)
    assert (state.room_id, state.subsidiary_id, state.terminated_at) == (3, 1, None)
    assert repo.find_session_state(999) is None
