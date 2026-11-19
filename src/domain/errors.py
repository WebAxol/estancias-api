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
