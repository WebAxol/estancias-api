from src.application.employee.password.change.change_command import (
    ChangePasswordCommand,
)
from src.application.errors import AuthenticationError, EmployeeNotFoundError
from src.domain.ports.employee_repository import EmployeeRepository
from src.domain.ports.password_hasher import PasswordHasher
from src.domain.ports.revoked_token_cache import RevokedTokenCache
class ChangePasswordUseCase:
    def __init__(
        self,
        employees: EmployeeRepository,
        hasher: PasswordHasher,
        revoked_tokens: RevokedTokenCache,
    ) -> None:
        self._employees = employees
        self._hasher = hasher
        self._revoked_tokens = revoked_tokens
    def execute(self, command: ChangePasswordCommand) -> None:
        """Verify the current password, store the new hash and revoke the token used.
        Raises AuthenticationError when the current password is wrong and
        EmployeeNotFoundError when the caller no longer exists. Nothing changes
        on failure.
        """
        session = command.principal.session
        employee = self._employees.find_by_id(session.employee_id)
        if employee is None:
            raise EmployeeNotFoundError("employee not found")
        if not self._hasher.verify(command.current_password, employee.password_hash):
            raise AuthenticationError("current password is incorrect")
        self._employees.update_password(
            employee.id, self._hasher.hash(command.new_password)
        )
        self._revoked_tokens.revoke(
            session.token_id, session.employee_id, session.expires_at
        )
