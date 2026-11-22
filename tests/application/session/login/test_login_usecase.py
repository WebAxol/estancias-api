import pytest

from src.application.errors import AuthenticationError
from src.application.session.login.login_command import LoginCommand
from src.application.session.login.login_usecase import LoginUseCase
from tests.fakes import (
    FakeEmployeeRepository,
    FakePasswordHasher,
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
def usecase(hasher, tokens):
    employees = FakeEmployeeRepository(make_employee())
    return LoginUseCase(employees, hasher, tokens)


def test_valid_credentials_return_issued_session(usecase, tokens):
    result = usecase.execute(LoginCommand("ana@example.com", "secret"))

    assert result.session.employee_id == 10
    assert result.session.role_id == 2
    assert result.access_token == f"jwt-{result.session.token_id}"
    assert tokens.calls == [(10, 2)]


def test_wrong_password_is_rejected_and_no_token_issued(usecase, tokens):
    with pytest.raises(AuthenticationError):
        usecase.execute(LoginCommand("ana@example.com", "wrong"))
    assert tokens.calls == []


def test_unknown_email_is_rejected_and_no_token_issued(usecase, tokens):
    with pytest.raises(AuthenticationError):
        usecase.execute(LoginCommand("nobody@example.com", "secret"))
    assert tokens.calls == []


def test_unknown_email_and_wrong_password_give_same_message(usecase):
    with pytest.raises(AuthenticationError) as unknown:
        usecase.execute(LoginCommand("nobody@example.com", "secret"))
    with pytest.raises(AuthenticationError) as wrong:
        usecase.execute(LoginCommand("ana@example.com", "wrong"))
    assert str(unknown.value) == str(wrong.value)


def test_password_is_verified_against_stored_hash(usecase, hasher):
    usecase.execute(LoginCommand("ana@example.com", "secret"))
    assert hasher.calls == [("secret", "hashed:secret")]


def test_each_login_issues_a_new_session(usecase):
    first = usecase.execute(LoginCommand("ana@example.com", "secret"))
    second = usecase.execute(LoginCommand("ana@example.com", "secret"))
    assert first.session.token_id != second.session.token_id
