from datetime import timedelta
import pytest
from src.application.errors import AuthenticationError, TooManyAttemptsError
from src.application.session.login.login_command import LoginCommand
from src.application.session.login.login_usecase import LoginUseCase
from src.domain.models.employee_view import EmployeeSessionState
from src.domain.models.role_name import RoleName
from tests.fakes import (
    DEFAULT_PERMISSIONS,
    NOW,
    FakeClock,
    FakeDeniedPermissionRepository,
    FakeEmployeeRepository,
    FakeSubsidiaryRepository,
    FakeLoginAttemptRepository,
    FakePasswordHasher,
    FakeRoleRepository,
    FakeTokenIssuer,
    make_employee,
)
@pytest.fixture
def hasher():
    return FakePasswordHasher()
@pytest.fixture
def tokens():
    return FakeTokenIssuer()
@pytest.fixture
def attempts():
    return FakeLoginAttemptRepository()
@pytest.fixture
def employees():
    return FakeEmployeeRepository(make_employee(room_id=5))
@pytest.fixture
def usecase(employees, hasher, tokens, attempts):
    return LoginUseCase(
        employees, FakeRoleRepository(), attempts, hasher, tokens, FakeClock(),
        FakeSubsidiaryRepository(), FakeDeniedPermissionRepository(),
    )
def test_valid_credentials_return_session_and_profile(usecase, tokens, attempts):
    result = usecase.execute(LoginCommand("ana@example.com", "secret"))
    issued, profile = result.issued, result.profile
    assert issued.session.employee_id == 10
    assert issued.access_token == f"jwt-{issued.session.token_id}"
    claims = tokens.calls[0]
    assert (claims.employee_id, claims.role_id) == (10, 2)
    assert claims.role_name is RoleName.COORDINATOR
    assert claims.subsidiary_id == 1
    assert profile.subsidiary.id == 1
    assert claims.permissions == DEFAULT_PERMISSIONS[RoleName.COORDINATOR]
    assert profile.name == "Ana" and profile.room_id == 5
    assert profile.role_name is RoleName.COORDINATOR
    assert profile.permissions == claims.permissions
    assert profile.privacy_notice_accepted is False
    assert attempts.attempts == [("ana@example.com", NOW, True)]
def test_director_has_no_subsidiary(hasher, tokens, attempts):
    employees = FakeEmployeeRepository(make_employee(role_id=4, subsidiary_id=3))
    uc = LoginUseCase(
        employees, FakeRoleRepository(), attempts, hasher, tokens, FakeClock(),
        FakeSubsidiaryRepository(), FakeDeniedPermissionRepository(),
    )
    result = uc.execute(LoginCommand("ana@example.com", "secret"))
    assert tokens.calls[0].subsidiary_id is None
    assert result.profile.subsidiary_id is None
    assert result.profile.subsidiary is None
def test_wrong_password_is_rejected_and_recorded(usecase, tokens, attempts):
    with pytest.raises(AuthenticationError):
        usecase.execute(LoginCommand("ana@example.com", "wrong"))
    assert tokens.calls == []
    assert attempts.attempts == [("ana@example.com", NOW, False)]
def test_unknown_email_is_rejected_recorded_and_checked_against_dummy(
    usecase, hasher, tokens, attempts
):
    with pytest.raises(AuthenticationError):
        usecase.execute(LoginCommand("nobody@example.com", "secret"))
    assert tokens.calls == []
    assert attempts.attempts == [("nobody@example.com", NOW, False)]
    assert len(hasher.calls) == 1 and hasher.calls[0][1] != "hashed:secret"
def test_terminated_employee_gets_the_same_error(usecase, employees):
    employees.session_states[10] = EmployeeSessionState(
        room_id=None, subsidiary_id=1, terminated_at=NOW.date(), last_change_at=None
    )
    with pytest.raises(AuthenticationError) as terminated:
        usecase.execute(LoginCommand("ana@example.com", "secret"))
    with pytest.raises(AuthenticationError) as wrong:
        usecase.execute(LoginCommand("ana@example.com", "wrong"))
    assert str(terminated.value) == str(wrong.value)
def test_lock_after_max_failures_skips_password_check_and_recording(
    usecase, hasher, attempts
):
    for _ in range(5):
        with pytest.raises(AuthenticationError):
            usecase.execute(LoginCommand("ana@example.com", "wrong"))
    calls, recorded = len(hasher.calls), len(attempts.attempts)
    with pytest.raises(TooManyAttemptsError):
        usecase.execute(LoginCommand("ana@example.com", "secret"))
    assert len(hasher.calls) == calls
    assert len(attempts.attempts) == recorded
def test_lock_ends_after_the_window(employees, hasher, tokens, attempts):
    clock = FakeClock()
    uc = LoginUseCase(
        employees, FakeRoleRepository(), attempts, hasher, tokens, clock,
        FakeSubsidiaryRepository(), FakeDeniedPermissionRepository(),
    )
    for _ in range(5):
        with pytest.raises(AuthenticationError):
            uc.execute(LoginCommand("ana@example.com", "wrong"))
    clock._now = NOW + timedelta(minutes=15, seconds=1)
    assert uc.execute(LoginCommand("ana@example.com", "secret")).issued
def test_success_resets_the_failure_count(usecase):
    for _ in range(4):
        with pytest.raises(AuthenticationError):
            usecase.execute(LoginCommand("ana@example.com", "wrong"))
    usecase.execute(LoginCommand("ana@example.com", "secret"))
    with pytest.raises(AuthenticationError):
        usecase.execute(LoginCommand("ana@example.com", "wrong"))
def test_denied_for_raising_propagates_and_issues_no_token(
    employees, hasher, tokens, attempts
):
    denied_permissions = FakeDeniedPermissionRepository(error=RuntimeError("boom"))
    uc = LoginUseCase(
        employees, FakeRoleRepository(), attempts, hasher, tokens, FakeClock(),
        FakeSubsidiaryRepository(), denied_permissions,
    )
    with pytest.raises(RuntimeError, match="boom"):
        uc.execute(LoginCommand("ana@example.com", "secret"))
    assert tokens.calls == []
    assert denied_permissions.denied_for_calls == [10]


def test_each_login_issues_a_new_session(usecase):
    first = usecase.execute(LoginCommand("ana@example.com", "secret"))
    second = usecase.execute(LoginCommand("ana@example.com", "secret"))
    assert first.issued.session.token_id != second.issued.session.token_id
