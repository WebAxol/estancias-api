from abc import ABC, abstractmethod

from src.domain.models.session import IssuedSession, Session
from src.domain.models.token_claims import TokenClaims


class TokenIssuer(ABC):
    @abstractmethod
    def issue(self, claims: TokenClaims) -> IssuedSession:
        """Create a session with a unique token_id and its encoded access token.

        The expiry comes from the adapter's configured TTL.
        """

    @abstractmethod
    def verify(self, access_token: str) -> Session:
        """Decode an access token and return its session.

        Raises InvalidTokenError when the token is malformed, has a bad
        signature, is expired, or lacks the `role_name` or `permissions`
        claims. It does not check revocation; use cases do.
        """
