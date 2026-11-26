from dataclasses import dataclass
from src.domain.models.role_name import RoleName
@dataclass(frozen=True)
class Profile:
    """Who the signed-in employee is, as returned by login and `GET /session`.
    `role_alias` and `subsidiary_name` are None until the tables that hold them
    are read (role aliases, subsidiaries); `privacy_notice_accepted` is False
    until the privacy notice is wired.
    """
    employee_id: int
    name: str
    email: str
    role_id: int
    role_name: RoleName
    role_alias: str | None
    subsidiary_id: int | None  # None for the Director
    subsidiary_name: str | None
    room_id: int | None
    permissions: frozenset[str]
    privacy_notice_accepted: bool = False
