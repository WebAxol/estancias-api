from dataclasses import dataclass
from datetime import datetime

from src.domain.errors import InvalidCapacitationError
from src.domain.models.employee import RecordMetadata


@dataclass(frozen=True)
class EmployeeCapacitation:
    """A capacitation required of an employee (`EmployeeCapacitation` table).

    A new assignment is pending. `accredited_at` and `expires_at` are None
    until the employee accredits it. `metadata` is the audit trail: who
    assigned it and when. `id` is None until the assignment is persisted.
    """

    employee_id: int
    capacitation_id: int
    metadata: RecordMetadata
    is_pending: bool = True
    accredited_at: datetime | None = None
    expires_at: datetime | None = None
    id: int | None = None

    def __post_init__(self) -> None:
        if self.is_pending and self.accredited_at is not None:
            raise InvalidCapacitationError("a pending assignment cannot be accredited")
