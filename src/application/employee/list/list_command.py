from dataclasses import dataclass
from src.application.errors import InvalidCommandError
from src.domain.models.paging import Page
from src.domain.models.principal import Principal


@dataclass(frozen=True)
class ListEmployeesCommand:
    """Filters of an employee listing, plus the caller doing it.

    `subsidiary_id` is optional. Without it, a caller with the local permission
    gets their own site and a caller with the global permission gets every site.
    `active=True` (default) hides terminated employees, `False` shows only them.
    `limit` and `offset` are checked when the page is built.
    `with_permissions` additionally requires `read.employee_permission` and
    reports each Coordinator's permission map.
    """

    principal: Principal
    subsidiary_id: int | None = None
    room_id: int | None = None
    personnel_type_id: int | None = None
    role_id: int | None = None
    active: bool = True
    limit: int = 200
    offset: int = 0
    with_permissions: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.principal, Principal):
            raise InvalidCommandError("principal is required")
        for name in ("subsidiary_id", "room_id", "personnel_type_id", "role_id"):
            value = getattr(self, name)
            if value is not None and not _is_id(value):
                raise InvalidCommandError(f"{name} must be a positive integer")
        if not isinstance(self.active, bool):
            raise InvalidCommandError("active must be true or false")
        if not isinstance(self.with_permissions, bool):
            raise InvalidCommandError("with_permissions must be true or false")
        Page(limit=self.limit, offset=self.offset)

    @property
    def page(self) -> Page:
        return Page(limit=self.limit, offset=self.offset)


def _is_id(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0
