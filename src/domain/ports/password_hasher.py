from abc import ABC, abstractmethod


class PasswordHasher(ABC):
    @abstractmethod
    def verify(self, plain_password: str, password_hash: str) -> bool:
        """Return True when the password matches the hash, False otherwise."""

    @abstractmethod
    def hash(self, plain_password: str) -> str:
        """Return a salted hash of the password suitable for storage."""
