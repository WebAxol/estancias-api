from abc import ABC, abstractmethod


class TokenExpiracyCache(ABC):
    """Holds revoked token ids until their natural expiry."""

    @abstractmethod
    def set_with_ttl(self, token_id: str, ttl_seconds: int) -> None:
        """Store the token id for ttl_seconds. Storing it again refreshes the TTL."""

    @abstractmethod
    def exists(self, token_id: str) -> bool:
        """Return True while the token id is stored, False otherwise."""
