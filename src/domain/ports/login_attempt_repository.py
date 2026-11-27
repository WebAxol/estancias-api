from abc import ABC, abstractmethod
from datetime import datetime


class LoginAttemptRepository(ABC):
    """Remembers login attempts per email so repeated failures can be throttled."""

    @abstractmethod
    def record(self, email: str, at: datetime, succeeded: bool) -> None:
        """Store one attempt. Emails are compared case-insensitively."""

    @abstractmethod
    def recent_failures(self, email: str, since: datetime) -> int:
        """Count failed attempts made after `since` and after the last successful one."""
