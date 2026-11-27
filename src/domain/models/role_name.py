from enum import Enum


class RoleName(Enum):
    """Role names. Values match `Role.name` in db/migrations/002."""

    EMPLOYEE = "Employee"
    COORDINATOR = "Coordinator"
    MANAGER = "Manager"
    DIRECTOR = "Director"
