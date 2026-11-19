from src.application.session.logout.logout_command import LogoutCommand
from src.domain.ports.clock import Clock
from src.domain.ports.token_expiracy_cache import TokenExpiracyCache


class LogoutUseCase:
    def __init__(
        self, 
        revoked_tokens: TokenExpiracyCache, 
        clock: Clock
    ) -> None:
    
        self._revoked_tokens = revoked_tokens
        self._clock = clock

    def execute(self, command: LogoutCommand) -> None:
        """Revoke the session's token until it would have expired anyway.

        Idempotent: an already expired session is a no-op, and revoking twice
        only refreshes the TTL.
        """
        session = command.session
        now = self._clock.now()
        if session.is_expired(now):
            return
        ttl_seconds = max(1, int((session.expires_at - now).total_seconds()))
        self._revoked_tokens.set_with_ttl(session.token_id, ttl_seconds)
