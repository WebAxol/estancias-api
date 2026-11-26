from dataclasses import dataclass


class Permission:
    """Permission names as seeded in db/migrations 004, 012 and 014.

    Use these constants instead of string literals: a typo raises
    AttributeError when the module is imported.
    """

    WRITE_ATTENDANCE_LOCAL = "write.attendance.local"
    READ_ATTENDANCE_LOCAL = "read.attendance.local"
    READ_ATTENDANCE_GLOBAL = "read.attendance.global"

    WRITE_EMPLOYEE_LOCAL = "write.employee.local"
    WRITE_EMPLOYEE_GLOBAL = "write.employee.global"
    READ_EMPLOYEE_LOCAL = "read.employee.local"
    READ_EMPLOYEE_GLOBAL = "read.employee.global"

    WRITE_INCIDENT_LOCAL = "write.incident.local"
    READ_INCIDENT_LOCAL = "read.incident.local"
    READ_INCIDENT_GLOBAL = "read.incident.global"

    WRITE_CAPACITATION_LOCAL = "write.capacitation.local"
    WRITE_CAPACITATION_GLOBAL = "write.capacitation.global"
    READ_CAPACITATION_LOCAL = "read.capacitation.local"
    READ_CAPACITATION_GLOBAL = "read.capacitation.global"

    WRITE_EMPLOYEE_CAPACITATION_LOCAL = "write.employee_capacitation.local"
    READ_EMPLOYEE_CAPACITATION_LOCAL = "read.employee_capacitation.local"
    READ_EMPLOYEE_CAPACITATION_GLOBAL = "read.employee_capacitation.global"

    WRITE_ROLE_ALIAS_LOCAL = "write.role_alias.local"

    READ_REPORT_LOCAL = "read.report.local"
    READ_REPORT_GLOBAL = "read.report.global"

    READ_COORDINATOR_LOCAL = "read.coordinator.local"
    READ_COORDINATOR_GLOBAL = "read.coordinator.global"

    READ_ARCO_REQUEST_GLOBAL = "read.arco_request.global"
    WRITE_ARCO_REQUEST_GLOBAL = "write.arco_request.global"


ALL_PERMISSIONS: frozenset[str] = frozenset(
    value
    for name, value in vars(Permission).items()
    if name.isupper() and isinstance(value, str)
)


@dataclass(frozen=True)
class Scope:
    """The rows a caller may reach.

    `subsidiary_id` None means all sites. `room_id` is set only for
    room-scoped attendance. `include_foundation` adds site 0 (courses).
    """

    subsidiary_id: int | None
    room_id: int | None = None
    include_foundation: bool = False

    @property
    def all_sites(self) -> bool:
        return self.subsidiary_id is None
