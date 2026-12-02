from dataclasses import dataclass
from src.domain.models.role_name import RoleName
from src.domain.models.subsidiary import Subsidiary
@dataclass(frozen=True)
class Profile:
    """Who the signed-in employee is, as returned by login and `GET /session`.
    `role_alias` is None until role aliases are read; `privacy_notice_accepted` is
    False until the privacy notice is wired. `subsidiary` is the caller's whole
    site, None for the Director (no site).
    """
    employee_id: int
    name: str
    email: str
    role_id: int
    role_name: RoleName
    role_alias: str | None
    subsidiary_id: int | None  # None for the Director
    room_id: int | None
    permissions: frozenset[str]
    privacy_notice_accepted: bool = False
    subsidiary: Subsidiary | None = None
