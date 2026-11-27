from datetime import date, timedelta

import pytest

from src.application.errors import AuthenticationError
from src.application.session.authenticate.authenticate_command import (
    AuthenticateCommand,
)
from src.application.session.authenticate.authenticate_usecase import (
    AuthenticateUseCase,
)
from src.domain.errors import InvalidTokenError
from src.domain.models.employee_view import EmployeeSessionState
from src.domain.ports.token_issuer import TokenIssuer
from tests.fakes import (
    NOW,
    FakeClock,
    FakeEmployeeRepository,
    FakeRevokedTokenCache,
    make_employee,
    make_session,
)


class StubTokenIssuer(TokenIssuer):
    def __init__(self, session=None, error=None) -> None:
        self.session = session
        self.error = error

    def issue(self, claims):
        raise NotImplementedError

    def verify(self, access_token):
        if self.error:
            raise self.error
        return self.session


def state(**overrides) -> EmployeeSessionState:
    data = dict(room_id=7, subsidiary_id=1, terminated_at=None, last_change_at=None)
    data.update(overrides)
    return EmployeeSessionState(**data)


def build(session=None, st=None, revoked=False, now=NOW, error=None, deleted=False):
    session = session or make_session()
    employees = FakeEmployeeRepository(make_employee(id=session.employee_id))
    if deleted:
        employees = FakeEmployeeRepository()
    elif st is not None:
        employees.session_states[session.employee_id] = st
    cache = FakeRevokedTokenCache()
    if revoked:
        cache.revoke(session.token_id, session.employee_id, session.expires_at)
    return AuthenticateUseCase(
        StubTokenIssuer(session, error), cache, employees, FakeClock(now)
    )


CMD = AuthenticateCommand(access_token="jwt")


def test_valid_token_returns_principal_with_current_room():
    session = make_session()
    principal = build(session, state(room_id=7)).execute(CMD)
    assert principal.session == session
    assert principal.room_id == 7


def test_hire_row_older_than_token_is_valid():
    st = state(last_change_at=NOW - timedelta(days=3))
    assert build(st=st).execute(CMD).employee_id == 10


def test_expired_token_is_rejected():
    session = make_session()
    with pytest.raises(AuthenticationError):
        build(session, now=session.expires_at).execute(CMD)


def test_invalid_token_error_propagates():
    with pytest.raises(InvalidTokenError):
        build(error=InvalidTokenError("bad")).execute(CMD)


def test_revoked_token_is_rejected():
    with pytest.raises(AuthenticationError):
        build(revoked=True).execute(CMD)


def test_deleted_caller_is_rejected():
    with pytest.raises(AuthenticationError):
        build(deleted=True).execute(CMD)


def test_terminated_caller_is_rejected():
    with pytest.raises(AuthenticationError):
        build(st=state(terminated_at=date(2024, 12, 31))).execute(CMD)


def test_change_two_seconds_after_issue_is_rejected():
    st = state(last_change_at=NOW + timedelta(seconds=2))
    with pytest.raises(AuthenticationError):
        build(st=st).execute(CMD)


def test_change_in_the_same_second_as_issue_is_valid():
    st = state(last_change_at=NOW + timedelta(milliseconds=900))
    assert build(st=st).execute(CMD).employee_id == 10


def test_empty_access_token_is_rejected_by_command():
    from src.application.errors import InvalidCommandError

    with pytest.raises(InvalidCommandError):
        AuthenticateCommand(access_token="")
