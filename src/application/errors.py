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
