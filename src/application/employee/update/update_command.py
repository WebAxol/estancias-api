from dataclasses import dataclass
from src.application.errors import InvalidCommandError
from src.domain.models.principal import Principal


@dataclass(frozen=True)
class UpdateEmployeeCommand:
    """Fields to update and the caller doing it.

    At least one of name, personnel_type_id, room_id, schedule_id, role_id or
    subsidiary_id must be present (not None). The caller must have write.employee.*
    and pass the authorization rules of section 3.4 of the requirements.
    """

    principal: Principal
    employee_id: int
    name: str | None = None
    personnel_type_id: int | None = None
    room_id: int | None = None
    schedule_id: int | None = None
    role_id: int | None = None
    subsidiary_id: int | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.principal, Principal):
            raise InvalidCommandError("principal is required")
        if (
            not isinstance(self.employee_id, int)
            or isinstance(self.employee_id, bool)
            or self.employee_id <= 0
        ):
            raise InvalidCommandError("employee_id must be a positive integer")

        updates = [
            self.name,
            self.personnel_type_id,
            self.room_id,
            self.schedule_id,
            self.role_id,
            self.subsidiary_id,
        ]
        if all(v is None for v in updates):
            raise InvalidCommandError("at least one field to update is required")

        if self.name is not None and not isinstance(self.name, str):
            raise InvalidCommandError("name must be a string")

        for field_name in (
            "personnel_type_id",
            "room_id",
            "schedule_id",
            "role_id",
            "subsidiary_id",
        ):
            value = getattr(self, field_name)
            if value is not None:
                if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
                    raise InvalidCommandError(f"{field_name} must be a positive integer")
