from src.application.employee.list.list_command import ListEmployeesCommand
from src.application.errors import AuthenticationError, EmployeeNotFoundError
from src.domain.models.employee import Employee
from src.domain.ports.clock import Clock
from src.domain.ports.employee_repository import EmployeeRepository
from src.domain.ports.revoked_token_cache import RevokedTokenCache


class ListEmployeesUseCase:
    def __init__(
        self,
        employees: EmployeeRepository,
        revoked_tokens: RevokedTokenCache,
        clock: Clock,
    ) -> None:
        self._employees = employees
        self._revoked_tokens = revoked_tokens
        self._clock = clock

    def execute(self, command: ListEmployeesCommand) -> list[Employee]:
        """Return the employees of the requested subsidiary (the caller's by default).

        Raises AuthenticationError when the session is expired or revoked, and
        EmployeeNotFoundError when the caller no longer exists.
        """
        session = command.session
        if session.is_expired(self._clock.now()) or self._revoked_tokens.is_revoked(
            session.token_id
        ):
            raise AuthenticationError("invalid session")

        subsidiary_id = command.subsidiary_id
        if subsidiary_id is None:
            caller = self._employees.find_by_id(session.employee_id)
            if caller is None:
                raise EmployeeNotFoundError("caller does not exist")
            subsidiary_id = caller.subsidiary_id

        return self._employees.list_by_subsidiary(subsidiary_id)
