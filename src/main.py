"""Composition root. Run from the repository root: `uvicorn --factory src.main:create_app`.

Environment variables:
  JWT_SECRET                  required, signing key for access tokens
  JWT_TTL_MINUTES             optional, default 60
  BOOTSTRAP_ADMIN_EMAIL       optional, seeds a first employee (in-memory storage starts empty)
  BOOTSTRAP_ADMIN_PASSWORD    required when BOOTSTRAP_ADMIN_EMAIL is set
  BOOTSTRAP_ADMIN_ROLE_ID     optional, default 1
  BOOTSTRAP_SUBSIDIARY_ID     optional, default 1
"""
import os
from datetime import timedelta

from fastapi import FastAPI

from src.application.attendance.list.list_usecase import ListAttendanceUseCase
from src.application.attendance.record.record_usecase import RecordAttendanceUseCase
from src.application.employee.list.list_usecase import ListEmployeesUseCase
from src.application.employee.register.register_usecase import RegisterEmployeeUseCase
from src.application.session.login.login_usecase import LoginUseCase
from src.application.session.logout.logout_usecase import LogoutUseCase
from src.domain.models.employee import Employee
from src.infrastructure.clock.system_clock import SystemClock
from src.infrastructure.controllers.attendance_http import AttendanceController
from src.infrastructure.controllers.employee_http import EmployeeController
from src.infrastructure.controllers.http_errors import register_error_handlers
from src.infrastructure.controllers.session_http import SessionController
from src.infrastructure.repository.memory_attendance_repository import (
    MemoryAttendanceRepository,
)
from src.infrastructure.repository.memory_employee_repository import (
    MemoryEmployeeRepository,
)
from src.infrastructure.routes.attendance import build_attendance_router
from src.infrastructure.routes.employee import build_employee_router
from src.infrastructure.routes.session import build_session_router
from src.infrastructure.security.bcrypt_password_hasher import BcryptPasswordHasher
from src.infrastructure.tokens.jwt_token_issuer import JwtTokenIssuer
from src.infrastructure.tokens.memory_revoked_token_cache import (
    MemoryRevokedTokenCache,
)


def create_app(env: dict[str, str] | None = None) -> FastAPI:
    env = dict(os.environ) if env is None else env

    secret = env.get("JWT_SECRET")
    if not secret:
        raise RuntimeError("JWT_SECRET environment variable is required")
    ttl = timedelta(minutes=int(env.get("JWT_TTL_MINUTES", "60")))

    clock = SystemClock()
    hasher = BcryptPasswordHasher()
    employees = MemoryEmployeeRepository()
    attendances = MemoryAttendanceRepository()
    revoked_tokens = MemoryRevokedTokenCache(clock)
    tokens = JwtTokenIssuer(secret, ttl, clock)

    admin_email = env.get("BOOTSTRAP_ADMIN_EMAIL")
    if admin_email:
        admin_password = env.get("BOOTSTRAP_ADMIN_PASSWORD")
        if not admin_password:
            raise RuntimeError("BOOTSTRAP_ADMIN_PASSWORD is required with BOOTSTRAP_ADMIN_EMAIL")
        employees.save(
            Employee(
                subsidiary_id=int(env.get("BOOTSTRAP_SUBSIDIARY_ID", "1")),
                role_id=int(env.get("BOOTSTRAP_ADMIN_ROLE_ID", "1")),
                name="Administrator",
                email=admin_email,
                password_hash=hasher.hash(admin_password),
            )
        )

    session_controller = SessionController(
        LoginUseCase(employees, hasher, tokens),
        LogoutUseCase(revoked_tokens),
        tokens,
    )
    employee_controller = EmployeeController(
        RegisterEmployeeUseCase(employees, hasher, revoked_tokens, clock),
        ListEmployeesUseCase(employees, revoked_tokens, clock),
        tokens,
    )

    attendance_controller = AttendanceController(
        RecordAttendanceUseCase(employees, attendances, revoked_tokens, clock),
        ListAttendanceUseCase(employees, attendances, revoked_tokens, clock),
        tokens,
    )
    app = FastAPI(title="Reto API", version="1")
    register_error_handlers(app)
    app.include_router(build_session_router(session_controller))
    app.include_router(build_employee_router(employee_controller))
    app.include_router(build_attendance_router(attendance_controller))
    return app

