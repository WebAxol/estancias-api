from dataclasses import dataclass
from datetime import timedelta
from src.application.errors import AuthenticationError, TooManyAttemptsError
from src.application.session.login.login_command import LoginCommand
from src.domain.models.profile import Profile
from src.domain.models.role_name import RoleName
from src.domain.models.session import IssuedSession
from src.domain.models.token_claims import TokenClaims
from src.domain.policies.login_throttle import is_locked
from src.domain.ports.clock import Clock
from src.domain.ports.denied_permission_repository import DeniedPermissionRepository
from src.domain.ports.employee_repository import EmployeeRepository
from src.domain.ports.login_attempt_repository import LoginAttemptRepository
from src.domain.ports.password_hasher import PasswordHasher
from src.domain.ports.role_repository import RoleRepository
from src.domain.ports.subsidiary_repository import SubsidiaryRepository
from src.domain.ports.token_issuer import TokenIssuer
@dataclass(frozen=True)
class LoginResult:
    issued: IssuedSession
    profile: Profile
class LoginUseCase:
    def __init__(
        self,
        employees: EmployeeRepository,
        roles: RoleRepository,
        attempts: LoginAttemptRepository,
        hasher: PasswordHasher,
        tokens: TokenIssuer,
        clock: Clock,
        subsidiaries: SubsidiaryRepository,
        denied_permissions: DeniedPermissionRepository,
        max_failures: int = 5,
        lock_minutes: int = 15,
    ) -> None:
        self._employees = employees
        self._roles = roles
        self._attempts = attempts
        self._hasher = hasher
        self._tokens = tokens
        self._clock = clock
        self._subsidiaries = subsidiaries
        self._denied_permissions = denied_permissions
        self._max_failures = max_failures
        self._lock = timedelta(minutes=lock_minutes)
        # Verified when the email is unknown so the response time does not
        # reveal whether the account exists.
        self._dummy_hash = hasher.hash("dummy-password-for-timing")
    def execute(self, command: LoginCommand) -> LoginResult:
        """Authenticate and return the issued session with the caller's profile.
        Raises TooManyAttemptsError when the email has reached the failure limit
        (the password is not checked and the attempt is not recorded). Raises
        AuthenticationError, with one message, for an unknown email, a wrong
        password or a terminated employee.
        """
        now = self._clock.now()
        failures = self._attempts.recent_failures(command.email, now - self._lock)
        if is_locked(failures, self._max_failures):
            raise TooManyAttemptsError("too many failed login attempts")
        employee = self._employees.find_by_email(command.email)
        stored_hash = employee.password_hash if employee else self._dummy_hash
        password_ok = self._hasher.verify(command.password, stored_hash)
        state = (
            self._employees.find_session_state(employee.id) if employee else None
        )
        role = self._roles.find_by_id(employee.role_id) if employee else None
        if (
            employee is None
            or not password_ok
            or state is None
            or state.terminated_at is not None
            or role is None
        ):
            self._attempts.record(command.email, now, False)
            raise AuthenticationError("invalid credentials")
        self._attempts.record(command.email, now, True)
        role_permissions = self._roles.permissions_for(employee.role_id)
        denied = self._denied_permissions.denied_for(employee.id)
        permissions = role_permissions - denied
        subsidiary_id = None if role.name is RoleName.DIRECTOR else employee.subsidiary_id
        issued = self._tokens.issue(
            TokenClaims(
                employee_id=employee.id,
                role_id=employee.role_id,
                role_name=role.name,
                subsidiary_id=subsidiary_id,
                permissions=permissions,
            )
        )
        site = (
            self._subsidiaries.find_by_id(subsidiary_id)
            if subsidiary_id is not None and subsidiary_id > 0
            else None
        )
        profile = Profile(
            employee_id=employee.id,
            name=employee.name,
            email=employee.email,
            role_id=employee.role_id,
            role_name=role.name,
            role_alias=None,
            subsidiary_id=subsidiary_id,
            room_id=state.room_id,
            permissions=permissions,
            subsidiary=site,
        )
        return LoginResult(issued=issued, profile=profile)
