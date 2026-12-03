class ApplicationError(Exception):
    """Base class for command and use case errors."""


class NotFoundError(ApplicationError):
    """Base class for "the referenced resource does not exist" (HTTP 404)."""


class ConflictError(ApplicationError):
    """Base class for "the request conflicts with the current state" (HTTP 409)."""


class IntegrityRuleError(ApplicationError):
    """A database integrity rule rejected the write (HTTP 400). The message is fixed text."""


class TooManyAttemptsError(ApplicationError):
    """Too many failed login attempts. The caller must wait (HTTP 429)."""


class InvalidCommandError(ApplicationError):
    """A command precondition failed. The message names the offending field."""


class AuthenticationError(ApplicationError):
    """Credentials are not valid. Deliberately does not say which part failed."""


class EmailAlreadyRegisteredError(ConflictError):
    """Another employee already uses this email."""


class EmployeeNotFoundError(NotFoundError):
    """The referenced employee does not exist."""


class ForbiddenError(ApplicationError):
    """The caller is not allowed to act on the referenced resource."""


class AttendanceAlreadyRecordedError(ConflictError):
    """An employee already has an attendance record for the day."""


class CapacitationNotFoundError(NotFoundError):
    """The referenced capacitation does not exist."""


class CapacitationAlreadyAssignedError(ConflictError):
    """The employee already has this capacitation pending."""


class IncidentTypeNotFoundError(NotFoundError):
    """The referenced incident type does not exist."""


class SubsidiaryNotFoundError(NotFoundError):
    """The referenced site does not exist."""


class RoomNotFoundError(NotFoundError):
    """The referenced room does not exist."""


class AssignmentNotFoundError(NotFoundError):
    """The referenced course assignment does not exist."""


class ArcoRequestNotFoundError(NotFoundError):
    """The referenced ARCO request does not exist."""


class RoleAliasNotFoundError(NotFoundError):
    """The referenced role alias does not exist."""


class ClientUuidConflictError(ConflictError):
    """The client_uuid is already used by a different record."""


class AlreadyTerminatedError(ConflictError):
    """The employee is already terminated."""


class AssignmentNotPendingError(ConflictError):
    """The course assignment is not pending."""


class ArcoRequestClosedError(ConflictError):
    """The ARCO request is already closed."""


class RoomNameTakenError(ConflictError):
    """Another room of the site already uses this name."""


class NoArrivalError(ConflictError):
    """The employee has no arrival registered for the day."""


class TargetRoleNotSupportedError(InvalidCommandError):
    """The target employee of a permission override is not a Coordinator."""


class UnknownPermissionError(InvalidCommandError):
    """A submitted permission name does not exist in the permission catalogue."""


class PermissionNotDeniableError(InvalidCommandError):
    """A submitted permission is outside the Coordinator role's permissions, or is non-deniable."""


class SelfPermissionChangeError(InvalidCommandError):
    """The caller tried to change their own permissions."""
