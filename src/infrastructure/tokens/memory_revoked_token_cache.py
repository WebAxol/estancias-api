from datetime import datetime
from threading import Lock

from src.domain.ports.clock import Clock
from src.domain.ports.revoked_token_cache import RevokedTokenCache


class MemoryRevokedTokenCache(RevokedTokenCache):
    """Process-local cache. Revocations are lost on restart and not shared across workers."""

    def __init__(self, clock: Clock) -> None:
        self._clock = clock
        self._revoked: dict[str, datetime] = {}
        self._lock = Lock()

    def revoke(self, token_id: str, employee_id: int, expires_at: datetime) -> None:
        with self._lock:
            now = self._clock.now()
            self._purge(now)
            if expires_at > now:
                self._revoked[token_id] = expires_at

    def is_revoked(self, token_id: str) -> bool:
        with self._lock:
            self._purge(self._clock.now())
            return token_id in self._revoked

    def _purge(self, now: datetime) -> None:
        for token_id in [t for t, exp in self._revoked.items() if exp <= now]:
            del self._revoked[token_id]
