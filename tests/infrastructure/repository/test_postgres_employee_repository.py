from datetime import timedelta

import pytest

from src.application.errors import EmailAlreadyRegisteredError
from src.domain.models.employee import Employee
from src.infrastructure.repository.postgres_employee_repository import (
    PostgresEmployeeRepository,
)


@pytest.fixture
def repo(clean_pg):
    with clean_pg.connection() as conn:
        conn.execute(
            "INSERT INTO Subsidiary (name) VALUES ('S1'), ('S2');"
        )
        conn.execute(
            "INSERT INTO Room (subsidiary_id, name) "
            "SELECT uniqueId, 'R' FROM Subsidiary WHERE name = 'S1'"
        )
    return PostgresEmployeeRepository(clean_pg)


def new_employee(email="a@x.com", subsidiary_id=None, room_id=None) -> Employee:
    return Employee(
        subsidiary_id=subsidiary_id, role_id=1, name="A", email=email,
        password_hash="h", room_id=room_id,
    )


def subsidiary_ids(pool):
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT uniqueId FROM Subsidiary WHERE uniqueId > 0 ORDER BY uniqueId"
        ).fetchall()
    return [r[0] for r in rows]


def room_id(pool):
    with pool.connection() as conn:
        return conn.execute("SELECT uniqueId FROM Room WHERE uniqueId > 0").fetchone()[0]


def test_save_assigns_id_and_finds_by_id_and_email(repo, clean_pg):
    s1, s2 = subsidiary_ids(clean_pg)
    first = repo.save(new_employee("a@x.com", s1))
    second = repo.save(new_employee("b@x.com", s2))
    assert second.id == first.id + 1
    assert repo.find_by_id(second.id).email == "b@x.com"
    assert repo.find_by_email("a@x.com").id == first.id
    assert repo.find_by_id(9999) is None and repo.find_by_email("z@x.com") is None


def test_round_trips_every_field(repo, clean_pg):
    s1, _ = subsidiary_ids(clean_pg)
    saved = repo.save(new_employee("a@x.com", s1, room_id(clean_pg)))
    found = repo.find_by_id(saved.id)
    assert found == saved
    assert (found.subsidiary_id, found.role_id, found.name, found.password_hash) == (
        s1, 1, "A", "h",
    )


def test_missing_room_is_none_and_stored_as_null_room(repo, clean_pg):
    s1, _ = subsidiary_ids(clean_pg)
    saved = repo.save(new_employee("a@x.com", s1))
    assert saved.room_id is None and repo.find_by_id(saved.id).room_id is None
    with clean_pg.connection() as conn:
        assert conn.execute("SELECT room_id FROM Employee").fetchone()[0] == 0


def test_list_by_subsidiary_filters(repo, clean_pg):
    s1, s2 = subsidiary_ids(clean_pg)
    repo.save(new_employee("a@x.com", s1))
    repo.save(new_employee("b@x.com", s2))
    assert [e.email for e in repo.list_by_subsidiary(s2)] == ["b@x.com"]
    assert repo.list_by_subsidiary(9999) == []


def test_list_by_room_filters(repo, clean_pg):
    s1, _ = subsidiary_ids(clean_pg)
    room = room_id(clean_pg)
    repo.save(new_employee("a@x.com", s1, room))
    repo.save(new_employee("b@x.com", s1))
    assert [e.email for e in repo.list_by_room(room)] == ["a@x.com"]
    assert repo.list_by_room(9999) == []


def test_duplicate_email_raises_email_already_registered(repo, clean_pg):
    s1, _ = subsidiary_ids(clean_pg)
    repo.save(new_employee("a@x.com", s1))
    with pytest.raises(EmailAlreadyRegisteredError):
        repo.save(new_employee("a@x.com", s1))


def test_session_state_hire_row_only(repo, clean_pg):
    s1, _ = subsidiary_ids(clean_pg)
    rid = room_id(clean_pg)
    saved = repo.save(new_employee("a@x.com", s1, rid))
    state = repo.find_session_state(saved.id)
    assert (state.room_id, state.subsidiary_id, state.terminated_at) == (rid, s1, None)
    assert state.last_change_at is not None


def test_session_state_none_room_and_unknown_id(repo, clean_pg):
    s1, _ = subsidiary_ids(clean_pg)
    saved = repo.save(new_employee("a@x.com", s1))
    assert repo.find_session_state(saved.id).room_id is None
    assert repo.find_session_state(9999) is None


def test_session_state_after_transfer_and_termination(repo, clean_pg):
    s1, s2 = subsidiary_ids(clean_pg)
    saved = repo.save(new_employee("a@x.com", s1))
    hired = repo.find_session_state(saved.id).last_change_at
    with clean_pg.connection() as conn:
        conn.execute(
            "UPDATE EmployeeChange SET changed_at = changed_at - interval '1 day' "
            "WHERE employee_id = %s",
            (saved.id,),
        )
        conn.execute(
            "UPDATE Employee SET subsidiary_id = %s WHERE id = %s", (s2, saved.id)
        )
    moved = repo.find_session_state(saved.id)
    assert moved.subsidiary_id == s2 and moved.terminated_at is None
    assert moved.last_change_at > hired - timedelta(days=1)
    with clean_pg.connection() as conn:
        conn.execute(
            "UPDATE Employee SET terminated_at = CURRENT_DATE WHERE id = %s",
            (saved.id,),
        )
    ended = repo.find_session_state(saved.id)
    assert ended.terminated_at is not None
    assert ended.last_change_at >= moved.last_change_at


def test_update_password_replaces_hash(repo):
    saved = repo.save(new_employee(subsidiary_id=subsidiary_ids(repo._pool)[0]))
    repo.update_password(saved.id, "new-hash")
    assert repo.find_by_id(saved.id).password_hash == "new-hash"
