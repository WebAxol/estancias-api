"""Integration test for terminate use case with authentication.

Tests that a token issued before the termination gets 401 afterwards.
"""
import pytest
from datetime import datetime, timedelta, timezone
from src.application.employee.terminate.terminate_command import (
    TerminateEmployeeCommand,
)
from src.application.employee.terminate.terminate_usecase import (
    TerminateEmployeeUseCase,
)
from src.application.session.authenticate.authenticate_command import (
    AuthenticateCommand,
)
from src.application.session.authenticate.authenticate_usecase import (
    AuthenticateUseCase,
)
from src.application.errors import AuthenticationError
from src.domain.models.role_name import RoleName
from src.domain.models.token_claims import TokenClaims
from src.infrastructure.tokens.jwt_token_issuer import JwtTokenIssuer
from tests.fakes import (
    FakeClock,
    FakeEmployeeRepository,
    FakeRevokedTokenCache,
    make_employee,
    make_principal,
)


@pytest.fixture
def setup():
    clock = FakeClock()
    employees = FakeEmployeeRepository(
        make_employee(id=10, email="employee@x.com", subsidiary_id=1, role_id=1),
        make_employee(id=20, email="manager@x.com", subsidiary_id=1, role_id=3),
    )
    revoked_tokens = FakeRevokedTokenCache()
    tokens = JwtTokenIssuer(
        secret="test_secret_at_least_32_chars_long",
        # Longer than the test timeline so rejection is due to termination, not expiry.
        ttl=timedelta(hours=8),
        clock=clock,
    )

    terminate_usecase = TerminateEmployeeUseCase(employees)
    auth_usecase = AuthenticateUseCase(tokens, revoked_tokens, employees, clock)

    return {
        "clock": clock,
        "employees": employees,
        "tokens": tokens,
        "terminate": terminate_usecase,
        "auth": auth_usecase,
    }


def test_token_issued_before_termination_gets_401_afterwards(setup):
    """A token issued before the termination should be rejected after termination."""
    tokens = setup["tokens"]
    terminate = setup["terminate"]
    auth = setup["auth"]
    employees = setup["employees"]

    # Issue a token for employee 10 at time T0
    t0 = datetime(2024, 1, 1, 10, 0, 0, tzinfo=timezone.utc)
    setup["clock"]._now = t0
    claims = TokenClaims(
        employee_id=10,
        role_id=1,
        role_name=RoleName.EMPLOYEE,
        subsidiary_id=1,
        permissions=frozenset(),
    )
    issued_session = tokens.issue(claims)
    token = issued_session.access_token

    # Verify the token works before termination
    principal = auth.execute(AuthenticateCommand(access_token=token))
    assert principal.session.employee_id == 10

    # Terminate the employee at time T1 (1 hour later)
    t1 = datetime(2024, 1, 1, 11, 0, 0, tzinfo=timezone.utc)
    setup["clock"]._now = t1
    manager_principal = make_principal(RoleName.MANAGER, employee_id=20, subsidiary_id=1)
    terminate.execute(
        TerminateEmployeeCommand(
            principal=manager_principal,
            employee_id=10,
            reason="Resignation",
        )
    )

    # Advance time slightly
    t2 = datetime(2024, 1, 1, 11, 0, 5, tzinfo=timezone.utc)
    setup["clock"]._now = t2

    # The old token should now be rejected with 401
    with pytest.raises(AuthenticationError, match="invalid session"):
        auth.execute(AuthenticateCommand(access_token=token))


def test_token_issued_after_reinstatement_works(setup):
    """After reinstatement, new tokens should work."""
    from src.application.employee.reinstate.reinstate_command import (
        ReinstateEmployeeCommand,
    )
    from src.application.employee.reinstate.reinstate_usecase import (
        ReinstateEmployeeUseCase,
    )

    tokens = setup["tokens"]
    employees = setup["employees"]
    terminate = setup["terminate"]
    auth = setup["auth"]
    reinstate = ReinstateEmployeeUseCase(employees)

    # Terminate the employee
    t0 = datetime(2024, 1, 1, 10, 0, 0, tzinfo=timezone.utc)
    setup["clock"]._now = t0
    manager_principal = make_principal(RoleName.MANAGER, employee_id=20, subsidiary_id=1)
    terminate.execute(
        TerminateEmployeeCommand(
            principal=manager_principal,
            employee_id=10,
            reason="Resignation",
        )
    )

    # Reinstate the employee
    t1 = datetime(2024, 1, 1, 11, 0, 0, tzinfo=timezone.utc)
    setup["clock"]._now = t1
    reinstate.execute(
        ReinstateEmployeeCommand(
            principal=manager_principal,
            employee_id=10,
        )
    )

    # Issue a new token after reinstatement
    t2 = datetime(2024, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
    setup["clock"]._now = t2
    claims = TokenClaims(
        employee_id=10,
        role_id=1,
        role_name=RoleName.EMPLOYEE,
        subsidiary_id=1,
        permissions=frozenset(),
    )
    issued_session = tokens.issue(claims)
    token = issued_session.access_token

    # The new token should work
    principal = auth.execute(AuthenticateCommand(access_token=token))
    assert principal.session.employee_id == 10

