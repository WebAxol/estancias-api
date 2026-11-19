from src.application.errors import AuthenticationError
from src.application.session.login.login_command import LoginCommand
from src.domain.models.session import IssuedSession
from src.domain.ports.employee_repository import EmployeeRepository
from src.domain.ports.password_hasher import PasswordHasher
from src.domain.ports.token_issuer import TokenIssuer


class LoginUseCase:
    def __init__(
        self,
        employees: EmployeeRepository,
        hasher: PasswordHasher,
        tokens: TokenIssuer,
    ) -> None:
    
        self._employees = employees
        self._hasher = hasher
        self._tokens = tokens

    def execute(self, command: LoginCommand) -> IssuedSession:
        """Authenticate and return the issued session.

        Raises AuthenticationError for an unknown email or a wrong password,
        with the same message for both so callers cannot enumerate accounts.
        """
        employee = self._employees.find_by_email(command.email)
        if employee is None or not self._hasher.verify(
            command.password, employee.password_hash
        ):
            raise AuthenticationError("invalid credentials")
        return self._tokens.issue(employee.id, employee.role_id)
