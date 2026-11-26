from datetime import timedelta

from src.infrastructure.tokens.memory_revoked_token_cache import MemoryRevokedTokenCache
from tests.fakes import NOW, FakeClock


def test_revoked_token_is_reported_until_expiry():
    clock = FakeClock()
    cache = MemoryRevokedTokenCache(clock)
    cache.revoke("t", 1, NOW + timedelta(minutes=5))
    assert cache.is_revoked("t")
    clock._now = NOW + timedelta(minutes=5)
    assert not cache.is_revoked("t")


def test_unknown_token_is_not_revoked():
    assert not MemoryRevokedTokenCache(FakeClock()).is_revoked("x")


def test_revoke_with_past_expiry_does_nothing_and_is_idempotent():
    cache = MemoryRevokedTokenCache(FakeClock())
    cache.revoke("old", 1, NOW - timedelta(seconds=1))
    assert not cache.is_revoked("old")
    cache.revoke("t", 1, NOW + timedelta(minutes=1))
    cache.revoke("t", 1, NOW + timedelta(minutes=1))
    assert cache.is_revoked("t")
