from dataclasses import dataclass

from src.domain.models.role_name import RoleName


@dataclass(frozen=True)
class TokenClaims:
    """What a token states about its employee, before expiry and id are added."""

    employee_id: int
    role_id: int
    role_name: RoleName
    subsidiary_id: int | None  # None for the Director
    permissions: frozenset[str]
