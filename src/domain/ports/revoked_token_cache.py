from abc import ABC, abstractmethod
from datetime import datetime


class RevokedTokenCache(ABC):
    """Remembers which tokens were revoked (logout) so they are rejected before they expire.

    An entry only matters until the token's own expiry, so adapters may drop it then.
    """

    @abstractmethod
    def revoke(self, token_id: str, employee_id: int, expires_at: datetime) -> None:
        """Mark the token as revoked until `expires_at`.

        Idempotent. Does nothing when `expires_at` is already in the past,
        since the token is invalid anyway.
        """

    @abstractmethod
    def is_revoked(self, token_id: str) -> bool:
        """Return True when the token was revoked and has not yet expired, False otherwise."""
