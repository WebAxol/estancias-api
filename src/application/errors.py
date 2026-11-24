class ApplicationError(Exception):
    """Base class for command and use case errors."""


class InvalidCommandError(ApplicationError):
    """A command precondition failed. The message names the offending field."""


class AuthenticationError(ApplicationError):
    """Credentials are not valid. Deliberately does not say which part failed."""


class EmailAlreadyRegisteredError(ApplicationError):
    """Another employee already uses this email."""


class EmployeeNotFoundError(ApplicationError):
    """The referenced employee does not exist."""


class ForbiddenError(ApplicationError):
    """The caller is not allowed to act on the referenced resource."""


class AttendanceAlreadyRecordedError(ApplicationError):
    """An employee already has an attendance record for the day."""


class CapacitationNotFoundError(ApplicationError):
    """The referenced capacitation does not exist."""


class CapacitationAlreadyAssignedError(ApplicationError):
    """The employee already has this capacitation pending."""


class IncidentTypeNotFoundError(ApplicationError):
    """The referenced incident type does not exist."""
