from abc import ABC, abstractmethod

from src.domain.models.session import IssuedSession, Session


class TokenIssuer(ABC):
    @abstractmethod
    def issue(self, employee_id: int, role_id: int) -> IssuedSession:
        """Create a session with a unique token_id and its encoded access token.

        The expiry comes from the adapter's configured TTL.
        """

    @abstractmethod
    def verify(self, access_token: str) -> Session:
        """Decode an access token and return its session.

        Raises InvalidTokenError when the token is malformed, has a bad
        signature, or is expired. It does not check revocation; use cases do.
        """
