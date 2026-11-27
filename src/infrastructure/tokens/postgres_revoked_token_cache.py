from datetime import datetime, timedelta
from threading import Lock

from psycopg_pool import ConnectionPool

from src.domain.ports.clock import Clock
from src.domain.ports.revoked_token_cache import RevokedTokenCache

_CLEANUP_INTERVAL = timedelta(hours=1)


class PostgresRevokedTokenCache(RevokedTokenCache):
    """Revocations stored in `RevokedToken`, so they survive restarts and are shared by workers.

    Expired rows are deleted at most once per hour, piggybacking on `revoke`.
    """

    def __init__(self, pool: ConnectionPool, clock: Clock) -> None:
        self._pool = pool
        self._clock = clock
        self._last_cleanup = clock.now()
        self._lock = Lock()

    def revoke(self, token_id: str, employee_id: int, expires_at: datetime) -> None:
        with self._pool.connection() as conn:
            conn.execute(
                """
                INSERT INTO RevokedToken (jti, employee_id, expires_at)
                SELECT %s, %s, %s WHERE %s > now()
                ON CONFLICT (jti) DO NOTHING
                """,
                (token_id, employee_id, expires_at, expires_at),
            )
        self._cleanup_if_due()

    def is_revoked(self, token_id: str) -> bool:
        with self._pool.connection() as conn:
            row = conn.execute(
                "SELECT 1 FROM RevokedToken WHERE jti = %s AND expires_at > now()",
                (token_id,),
            ).fetchone()
        return row is not None

    def _cleanup_if_due(self) -> None:
        now = self._clock.now()
        with self._lock:
            if now - self._last_cleanup < _CLEANUP_INTERVAL:
                return
            self._last_cleanup = now
        with self._pool.connection() as conn:
            conn.execute("DELETE FROM RevokedToken WHERE expires_at <= now()")
