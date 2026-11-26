from dataclasses import dataclass

from src.domain.models.role_name import RoleName
from src.domain.models.session import Session

__all__ = ["Principal", "RoleName"]


@dataclass(frozen=True)
class Principal:
    """A session confirmed against the database.

    `room_id` is the caller's current room, read when authenticating.
    """

    session: Session
    room_id: int | None

    def has(self, permission: str) -> bool:
        return permission in self.session.permissions

    @property
    def employee_id(self) -> int:
        return self.session.employee_id

    @property
    def role_name(self) -> RoleName:
        return self.session.role_name

    @property
    def subsidiary_id(self) -> int | None:
        return self.session.subsidiary_id

    @property
    def permissions(self) -> frozenset[str]:
        return self.session.permissions
