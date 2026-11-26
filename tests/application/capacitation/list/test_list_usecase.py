from datetime import timedelta

import pytest

from src.application.capacitation.list.list_command import ListCapacitationsCommand
from src.application.capacitation.list.list_usecase import ListCapacitationsUseCase
from src.application.errors import AuthenticationError
from tests.fakes import (
    NOW,
    FakeCapacitationRepository,
    FakeClock,
    FakeEmployeeRepository,
    FakeRevokedTokenCache,
    make_capacitation,
    make_employee,
    make_session,
)


@pytest.fixture
def revoked():
    return FakeRevokedTokenCache()


def build(revoked, capacitations=(), employees=()):
    return ListCapacitationsUseCase(
        FakeEmployeeRepository(*employees),
        FakeCapacitationRepository(*capacitations),
        revoked,
        FakeClock(),
    )


def command(session=None):
    return ListCapacitationsCommand(session=session or make_session())


def test_returns_empty_list_when_there_are_none(revoked):
    assert build(revoked).execute(command()) == []


def test_lists_all_with_creator_name_and_date(revoked):
    ana = make_employee(id=10, name="Ana", email="ana@x.com", subsidiary_id=1)
    bob = make_employee(id=11, name="Bob", email="bob@x.com", subsidiary_id=2)
    first = make_capacitation(id=1)
    second = make_capacitation(id=2)
    object.__setattr__(
        second,
        "metadata",
        type(second.metadata)(
            created_by=11, lastly_updated_by=11, created_at=NOW, lastly_updated_at=NOW
        ),
    )
    result = build(revoked, [first, second], [ana, bob]).execute(command())

    assert [(r.capacitation.id, r.created_by_name) for r in result] == [
        (1, "Ana"),
        (2, "Bob"),
    ]
    assert result[0].capacitation.metadata.created_at == NOW


def test_unknown_creator_gives_none_name(revoked):
    result = build(revoked, [make_capacitation()]).execute(command())
    assert result[0].created_by_name is None


def test_expired_session_is_rejected(revoked):
    session = make_session(
        issued_at=NOW - timedelta(hours=2), expires_at=NOW - timedelta(hours=1)
    )
    with pytest.raises(AuthenticationError):
        build(revoked).execute(command(session))


def test_revoked_session_is_rejected(revoked):
    revoked.revoke("token-1", 1, NOW + timedelta(hours=1))
    with pytest.raises(AuthenticationError):
        build(revoked).execute(command())
