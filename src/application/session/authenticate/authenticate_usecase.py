from src.application.errors import AuthenticationError
from src.application.session.authenticate.authenticate_command import (
    AuthenticateCommand,
)
from src.domain.models.principal import Principal
from src.domain.ports.clock import Clock
from src.domain.ports.employee_repository import EmployeeRepository
from src.domain.ports.revoked_token_cache import RevokedTokenCache
from src.domain.ports.token_issuer import TokenIssuer


class AuthenticateUseCase:
    def __init__(
        self,
        tokens: TokenIssuer,
        revoked_tokens: RevokedTokenCache,
        employees: EmployeeRepository,
        clock: Clock,
    ) -> None:
        self._tokens = tokens
        self._revoked_tokens = revoked_tokens
        self._employees = employees
        self._clock = clock

    def execute(self, command: AuthenticateCommand) -> Principal:
        """Confirm the token against the database and return the caller's Principal.

        Raises InvalidTokenError when the token is malformed or has a bad signature,
        and AuthenticationError when it is expired or revoked, the employee no longer
        exists or is terminated, or a role, site, room or termination change happened
        after the token was issued (compared at one-second precision).
        """
        session = self._tokens.verify(command.access_token)
        if session.is_expired(self._clock.now()):
            raise AuthenticationError("invalid session")
        if self._revoked_tokens.is_revoked(session.token_id):
            raise AuthenticationError("invalid session")

        state = self._employees.find_session_state(session.employee_id)
        if state is None or state.terminated_at is not None:
            raise AuthenticationError("invalid session")
        if state.last_change_at is not None:
            changed = state.last_change_at.replace(microsecond=0)
            if changed > session.issued_at.replace(microsecond=0):
                raise AuthenticationError("invalid session")

        return Principal(session=session, room_id=state.room_id)
