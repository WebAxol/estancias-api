"""Property 10 of coordinator-permission-overrides (design: Correctness Properties).

Token invalidation matches truncated-second comparison exactly: for all pairs of a
token issue time and an employee's Last_Change_At, AuthenticateUseCase rejects the
token because of a change if and only if Last_Change_At truncated to whole seconds
is strictly later than the issue time truncated to whole seconds; equal truncated
seconds never reject.

No production code change is expected for this task: it exercises the existing
`find_session_state` / token-issue-time comparison in
`src/application/session/authenticate/authenticate_usecase.py`.
"""

from datetime import timedelta

import pytest
from hypothesis import given, strategies as st

from src.application.errors import AuthenticationError
from src.application.session.authenticate.authenticate_command import (
    AuthenticateCommand,
)
from src.application.session.authenticate.authenticate_usecase import (
    AuthenticateUseCase,
)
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

CMD = AuthenticateCommand(access_token="jwt")

# Offsets (in whole and fractional seconds) applied to NOW to build issue times and
# Last_Change_At values; wide enough to exercise equal, earlier and later truncated
# seconds in both directions.
_offsets = st.integers(min_value=-5, max_value=5)
_millis = st.integers(min_value=0, max_value=999)


class StubTokenIssuer(TokenIssuer):
    def __init__(self, session) -> None:
        self.session = session

    def issue(self, claims):
        raise NotImplementedError

    def verify(self, access_token):
        return self.session


def _build(session, last_change_at):
    employees = FakeEmployeeRepository(make_employee(id=session.employee_id))
    employees.session_states[session.employee_id] = EmployeeSessionState(
        room_id=7,
        subsidiary_id=1,
        terminated_at=None,
        last_change_at=last_change_at,
    )
    return AuthenticateUseCase(
        StubTokenIssuer(session),
        FakeRevokedTokenCache(),
        employees,
        FakeClock(NOW),
    )


@given(_offsets, _millis, _offsets, _millis)
def test_truncated_second_comparison_matches_rejection_exactly(
    issued_offset, issued_millis, change_offset, change_millis
):
    """**Validates: Requirements 8.4, 8.5, 8.10**"""
    issued_at = NOW + timedelta(seconds=issued_offset, milliseconds=issued_millis)
    last_change_at = NOW + timedelta(seconds=change_offset, milliseconds=change_millis)
    session = make_session(
        issued_at=issued_at, expires_at=issued_at + timedelta(hours=1)
    )

    use_case = _build(session, last_change_at)

    truncated_issued = issued_at.replace(microsecond=0)
    truncated_change = last_change_at.replace(microsecond=0)
    expect_rejection = truncated_change > truncated_issued

    if expect_rejection:
        with pytest.raises(AuthenticationError):
            use_case.execute(CMD)
    else:
        assert use_case.execute(CMD).session == session


@given(_offsets)
def test_equal_truncated_seconds_never_rejects_regardless_of_microseconds(offset):
    """Equal truncated seconds never reject, even with differing sub-second parts.

    **Validates: Requirements 8.5, 8.10**
    """
    base = NOW + timedelta(seconds=offset)
    issued_at = base + timedelta(milliseconds=999)
    last_change_at = base + timedelta(milliseconds=1)
    session = make_session(
        issued_at=issued_at, expires_at=issued_at + timedelta(hours=1)
    )

    use_case = _build(session, last_change_at)

    assert use_case.execute(CMD).session == session


@given(_offsets, _millis)
def test_no_last_change_at_never_rejects(offset, millis):
    """A None Last_Change_At (no change on record) never triggers this rule."""
    issued_at = NOW + timedelta(seconds=offset, milliseconds=millis)
    session = make_session(
        issued_at=issued_at, expires_at=issued_at + timedelta(hours=1)
    )

    use_case = _build(session, None)

    assert use_case.execute(CMD).session == session
