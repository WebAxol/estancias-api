from src.application.employee.register.register_command import RegisterEmployeeCommand
from src.application.errors import (
    AuthenticationError,
    EmailAlreadyRegisteredError,
    EmployeeNotFoundError,
)
from src.domain.models.employee import Employee
from src.domain.ports.clock import Clock
from src.domain.ports.employee_repository import EmployeeRepository
from src.domain.ports.password_hasher import PasswordHasher
from src.domain.ports.revoked_token_cache import RevokedTokenCache


class RegisterEmployeeUseCase:
    def __init__(
        self,
        employees: EmployeeRepository,
        hasher: PasswordHasher,
        revoked_tokens: RevokedTokenCache,
        clock: Clock,
    ) -> None:
        self._employees = employees
        self._hasher = hasher
        self._revoked_tokens = revoked_tokens
        self._clock = clock

    def execute(self, command: RegisterEmployeeCommand) -> Employee:
        """Register a new employee and return it with its generated id.

        Raises AuthenticationError when the session is expired or revoked,
        EmployeeNotFoundError when the operator no longer exists, and
        EmailAlreadyRegisteredError when the email is taken.
        """

        session = command.session
        if session.is_expired(self._clock.now()) or self._revoked_tokens.is_revoked(
            session.token_id
        ):
            raise AuthenticationError("invalid session")

        subsidiary_id = command.subsidiary_id
        if subsidiary_id is None:
            operator = self._employees.find_by_id(session.employee_id)
            if operator is None:
                raise EmployeeNotFoundError("operator does not exist")
            subsidiary_id = operator.subsidiary_id

        if self._employees.find_by_email(command.email) is not None:
            raise EmailAlreadyRegisteredError("email is already registered")

        employee = Employee(
            subsidiary_id=subsidiary_id,
            role_id=command.role_id,
            name=command.name,
            email=command.email,
            password_hash=self._hasher.hash(command.password),
        )
        return self._employees.save(employee, session.employee_id)
