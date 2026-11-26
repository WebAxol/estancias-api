from datetime import timedelta

import pytest

from src.application.errors import AuthenticationError, EmployeeNotFoundError
from src.application.incident.list.list_command import ListIncidentsCommand
from src.application.incident.list.list_usecase import ListIncidentsUseCase
from tests.fakes import (
    NOW,
    FakeClock,
    FakeEmployeeRepository,
    FakeIncidentRepository,
    FakeRevokedTokenCache,
    make_employee,
    make_incident,
    make_session,
)

EMPLOYEES = (
    make_employee(id=10),
    make_employee(id=11, email="bob@example.com"),
    make_employee(id=20, email="eve@example.com", subsidiary_id=2),
)
SUBSIDIARIES = {10: 1, 11: 1, 20: 2}


@pytest.fixture
def revoked():
    return FakeRevokedTokenCache()


def build(revoked, *incidents):
    return ListIncidentsUseCase(
        FakeEmployeeRepository(*EMPLOYEES),
        FakeIncidentRepository(*incidents, subsidiary_by_employee=SUBSIDIARIES),
        revoked,
        FakeClock(),
    )


def command(session=None):
    return ListIncidentsCommand(session=session or make_session())


def test_returns_empty_list_when_there_are_none(revoked):
    assert build(revoked).execute(command()) == []


def test_lists_only_incidents_of_the_callers_subsidiary(revoked):
    mine = make_incident(id=1, created_by=10)
    also_mine = make_incident(id=2, created_by=11, employee_ids=(10, 11))
    other = make_incident(id=3, created_by=20, employee_ids=(20,))

    result = build(revoked, mine, other, also_mine).execute(command())

    assert result == [mine, also_mine]


def test_other_subsidiary_caller_sees_only_their_own(revoked):
    other = make_incident(id=3, created_by=20, employee_ids=(20,))
    session = make_session(employee_id=20)

    result = build(revoked, make_incident(id=1), other).execute(command(session))

    assert result == [other]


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


def test_unknown_caller_is_rejected(revoked):
    with pytest.raises(EmployeeNotFoundError, match="caller"):
        build(revoked).execute(command(make_session(employee_id=99)))
