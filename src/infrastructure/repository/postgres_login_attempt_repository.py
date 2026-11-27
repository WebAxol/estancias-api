from datetime import datetime, timedelta
from threading import Lock

from psycopg_pool import ConnectionPool

from src.domain.ports.clock import Clock
from src.domain.ports.login_attempt_repository import LoginAttemptRepository

_CLEANUP_INTERVAL = timedelta(hours=1)
_RETENTION = timedelta(days=1)


class PostgresLoginAttemptRepository(LoginAttemptRepository):
    """Attempts stored in `LoginAttempt`. Rows older than one day are deleted
    at most once per hour, piggybacking on `record`.
    """

    def __init__(self, pool: ConnectionPool, clock: Clock) -> None:
        self._pool = pool
        self._clock = clock
        self._last_cleanup = clock.now()
        self._lock = Lock()

    def record(self, email: str, at: datetime, succeeded: bool) -> None:
        with self._pool.connection() as conn:
            conn.execute(
                "INSERT INTO LoginAttempt (email, attempted_at, succeeded) VALUES (%s, %s, %s)",
                (email, at, succeeded),
            )
        self._cleanup_if_due()

    def recent_failures(self, email: str, since: datetime) -> int:
        with self._pool.connection() as conn:
            row = conn.execute(
                """
                SELECT count(*) FROM LoginAttempt
                WHERE lower(email) = lower(%s)
                  AND NOT succeeded
                  AND attempted_at > %s
                  AND attempted_at > COALESCE(
                      (SELECT max(attempted_at) FROM LoginAttempt
                       WHERE lower(email) = lower(%s) AND succeeded),
                      '-infinity'::timestamptz)
                """,
                (email, since, email),
            ).fetchone()
        return row[0]

    def _cleanup_if_due(self) -> None:
        now = self._clock.now()
        with self._lock:
            if now - self._last_cleanup < _CLEANUP_INTERVAL:
                return
            self._last_cleanup = now
        with self._pool.connection() as conn:
            conn.execute("DELETE FROM LoginAttempt WHERE attempted_at < %s", (now - _RETENTION,))
