from src.application.session.logout.logout_command import LogoutCommand
from src.domain.ports.revoked_token_cache import RevokedTokenCache


class LogoutUseCase:
    def __init__(self, revoked_tokens: RevokedTokenCache) -> None:
        self._revoked_tokens = revoked_tokens

    def execute(self, command: LogoutCommand) -> None:
        """Revoke the session's token. Idempotent."""
        session = command.session
        self._revoked_tokens.revoke(session.token_id, session.employee_id, session.expires_at)
