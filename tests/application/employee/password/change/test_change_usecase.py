import pytest
from src.application.employee.password.change.change_command import (
    ChangePasswordCommand,
)
from src.application.employee.password.change.change_usecase import (
    ChangePasswordUseCase,
)
from src.application.errors import AuthenticationError, EmployeeNotFoundError
from tests.fakes import (
    FakeEmployeeRepository,
    FakePasswordHasher,
    FakeRevokedTokenCache,
    make_employee,
    make_principal,
)


def setup(employee=None):
    employee = employee or make_employee(id=10, password_hash="hashed:oldpass12")
    repo = FakeEmployeeRepository(employee)
    cache = FakeRevokedTokenCache()
    use_case = ChangePasswordUseCase(repo, FakePasswordHasher(), cache)
    principal = make_principal(token_id="tok-1", employee_id=10)
    return use_case, repo, cache, principal


def test_changes_hash_and_revokes_token_used():
    use_case, repo, cache, principal = setup()
    use_case.execute(ChangePasswordCommand(principal, "oldpass12", "newpass123"))
    assert repo.find_by_id(10).password_hash == "hashed:newpass123"
    assert cache.is_revoked("tok-1")
    assert cache.revoked_by["tok-1"] == 10


def test_wrong_current_password_changes_nothing():
    use_case, repo, cache, principal = setup()
    with pytest.raises(AuthenticationError):
        use_case.execute(ChangePasswordCommand(principal, "wrongpass", "newpass123"))
    assert repo.find_by_id(10).password_hash == "hashed:oldpass12"
    assert not cache.is_revoked("tok-1")


def test_unknown_caller_is_not_found():
    use_case, _, cache, _ = setup()
    ghost = make_principal(token_id="tok-2", employee_id=999)
    with pytest.raises(EmployeeNotFoundError):
        use_case.execute(ChangePasswordCommand(ghost, "oldpass12", "newpass123"))
    assert not cache.is_revoked("tok-2")


def test_token_cannot_be_reused_after_change():
    use_case, _, cache, principal = setup()
    use_case.execute(ChangePasswordCommand(principal, "oldpass12", "newpass123"))
    assert cache.is_revoked(principal.session.token_id)
