from src.domain.policies.login_throttle import is_locked


def test_below_limit_is_not_locked():
    assert not is_locked(4, 5)


def test_at_limit_is_locked():
    assert is_locked(5, 5)
    assert is_locked(9, 5)
