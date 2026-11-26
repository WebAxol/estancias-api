from dataclasses import dataclass, field
from datetime import datetime

from src.domain.errors import InvalidSessionError
from src.domain.models.role_name import RoleName


@dataclass(frozen=True)
class Session:
    """An authenticated session for an employee.

    `token_id` uniquely identifies the issued token so it can be revoked
    (logout) through the token expiry cache.
    """

    employee_id: int
    role_id: int
    role_name: RoleName
    subsidiary_id: int | None  # None for the Director
    permissions: frozenset[str]
    token_id: str
    issued_at: datetime
    expires_at: datetime

    def __post_init__(self) -> None:
        if not self.token_id:
            raise InvalidSessionError("token_id must not be empty")
        if self.expires_at <= self.issued_at:
            raise InvalidSessionError("expires_at must be later than issued_at")

    def is_expired(self, now: datetime) -> bool:
        return now >= self.expires_at


@dataclass(frozen=True)
class IssuedSession:
    """A session together with the encoded token handed to the client."""

    session: Session
    access_token: str = field(repr=False)
