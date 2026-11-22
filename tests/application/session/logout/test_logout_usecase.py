from datetime import timedelta

from src.application.session.logout.logout_command import LogoutCommand
from src.application.session.logout.logout_usecase import LogoutUseCase
from tests.fakes import NOW, FakeRevokedTokenCache, make_session


def test_logout_revokes_token_until_session_expiry():
    cache = FakeRevokedTokenCache()
    session = make_session(token_id="abc", expires_at=NOW + timedelta(hours=2))

    LogoutUseCase(cache).execute(LogoutCommand(session))

    assert cache.is_revoked("abc")
    assert cache.revoked["abc"] == session.expires_at


def test_logout_does_not_revoke_other_tokens():
    cache = FakeRevokedTokenCache()

    LogoutUseCase(cache).execute(LogoutCommand(make_session(token_id="abc")))

    assert not cache.is_revoked("other")


def test_logout_is_idempotent():
    cache = FakeRevokedTokenCache()
    usecase = LogoutUseCase(cache)
    command = LogoutCommand(make_session(token_id="abc"))

    usecase.execute(command)
    usecase.execute(command)

    assert list(cache.revoked) == ["abc"]


def test_logout_returns_nothing():
    result = LogoutUseCase(FakeRevokedTokenCache()).execute(LogoutCommand(make_session()))
    assert result is None
