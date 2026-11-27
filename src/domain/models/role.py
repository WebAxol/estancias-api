from dataclasses import dataclass

from src.domain.models.role_name import RoleName


@dataclass(frozen=True)
class Role:
    id: int
    name: RoleName
    description: str | None = None
