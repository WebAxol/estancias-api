class DomainError(Exception):
    """Base class for errors raised when a domain invariant is broken."""


class InvalidEmployeeError(DomainError):
    pass


class InvalidScheduleError(DomainError):
    pass


class InvalidAttendanceError(DomainError):
    pass


class InvalidSessionError(DomainError):
    pass


class InvalidTokenError(DomainError):
    """The access token is malformed, has a bad signature, or is expired."""


class InvalidCapacitationError(DomainError):
    pass


class InvalidIncidentError(DomainError):
    pass
