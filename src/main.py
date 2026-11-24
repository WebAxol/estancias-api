"""Composition root. Run from the repository root: `uvicorn --factory src.main:create_app`.

Environment variables:
  JWT_SECRET                  required, signing key for access tokens
  JWT_TTL_MINUTES             optional, default 60
  POSTGRES_DB                 optional, database name. When set, employees, attendance and capacitations
                              are stored in PostgreSQL. Without it they are kept in memory and lost
                              on restart. Same variable names as ../db/.env
  POSTGRES_USER               required when POSTGRES_DB is set
  POSTGRES_PASSWORD           required when POSTGRES_DB is set
  POSTGRES_HOST               optional, default localhost
  POSTGRES_PORT               optional, default 5432
  DB_POOL_MAX_SIZE            optional, default 10
  BOOTSTRAP_ADMIN_EMAIL       optional, creates a first employee if that email does not exist yet
  BOOTSTRAP_ADMIN_PASSWORD    required when BOOTSTRAP_ADMIN_EMAIL is set
  BOOTSTRAP_ADMIN_ROLE_ID     optional, default 1
  BOOTSTRAP_SUBSIDIARY_ID     optional, default 1
"""
import os
from contextlib import asynccontextmanager
from datetime import timedelta

from fastapi import FastAPI
from psycopg.conninfo import make_conninfo
from psycopg_pool import ConnectionPool

from src.application.attendance.list.list_usecase import ListAttendanceUseCase
from src.application.attendance.record.record_usecase import RecordAttendanceUseCase
from src.application.capacitation.assign.assign_usecase import (
    AssignCapacitationUseCase,
)
from src.application.capacitation.create.create_usecase import (
    CreateCapacitationUseCase,
)
from src.application.employee.list.list_usecase import ListEmployeesUseCase
from src.application.employee.register.register_usecase import RegisterEmployeeUseCase
from src.application.session.login.login_usecase import LoginUseCase
from src.application.session.logout.logout_usecase import LogoutUseCase
from src.domain.models.employee import Employee
from src.infrastructure.clock.system_clock import SystemClock
from src.infrastructure.controllers.attendance_http import AttendanceController
from src.infrastructure.controllers.capacitation_http import CapacitationController
from src.infrastructure.controllers.employee_http import EmployeeController
from src.infrastructure.controllers.http_errors import register_error_handlers
from src.infrastructure.controllers.session_http import SessionController
from src.infrastructure.repository.memory_attendance_repository import (
    MemoryAttendanceRepository,
)
from src.infrastructure.repository.memory_capacitation_repository import (
    MemoryCapacitationRepository,
)
from src.infrastructure.repository.memory_employee_capacitation_repository import (
    MemoryEmployeeCapacitationRepository,
)
from src.infrastructure.repository.postgres_employee_repository import (
    PostgresEmployeeRepository
)
from src.infrastructure.repository.postgres_attendance_repository import (
    PostgresAttendanceRepository,
)
from src.infrastructure.repository.postgres_capacitation_repository import (
    PostgresCapacitationRepository,
)
from src.infrastructure.repository.postgres_employee_capacitation_repository import (
    PostgresEmployeeCapacitationRepository,
)
from src.infrastructure.repository.postgres_employee_repository import (
    PostgresEmployeeRepository,
)
from src.infrastructure.routes.attendance import build_attendance_router
from src.infrastructure.routes.capacitation import build_capacitation_router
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
    pool: ConnectionPool | None = None
    database = env.get("POSTGRES_DB")
    if database:
        user, password = env.get("POSTGRES_USER"), env.get("POSTGRES_PASSWORD")
        if not user or not password:
            raise RuntimeError("POSTGRES_USER and POSTGRES_PASSWORD are required with POSTGRES_DB")
        pool = ConnectionPool(
            make_conninfo(
                host=env.get("POSTGRES_HOST", "localhost"),
                port=env.get("POSTGRES_PORT", "5432"),
                dbname=database,
                user=user,
                password=password,
            ),
            min_size=1,
            max_size=int(env.get("DB_POOL_MAX_SIZE", "10")),
            open=False,
        )
        pool.open(wait=True, timeout=10)  # fail fast when the database is unreachable
        employees = PostgresEmployeeRepository(pool)
        attendances = PostgresAttendanceRepository(pool)
        capacitations = PostgresCapacitationRepository(pool)
        assignments = PostgresEmployeeCapacitationRepository(pool)
    else:
        employees = MemoryEmployeeRepository()
        attendances = MemoryAttendanceRepository()
        capacitations = MemoryCapacitationRepository()
        assignments = MemoryEmployeeCapacitationRepository()
    revoked_tokens = MemoryRevokedTokenCache(clock)
    tokens = JwtTokenIssuer(secret, ttl, clock)

    admin_email = env.get("BOOTSTRAP_ADMIN_EMAIL")
    if admin_email:
        admin_password = env.get("BOOTSTRAP_ADMIN_PASSWORD")
        if not admin_password:
            raise RuntimeError("BOOTSTRAP_ADMIN_PASSWORD is required with BOOTSTRAP_ADMIN_EMAIL")
        if employees.find_by_email(admin_email) is None:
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
    capacitation_controller = CapacitationController(
        CreateCapacitationUseCase(employees, capacitations, revoked_tokens, clock),
        AssignCapacitationUseCase(
            employees, capacitations, assignments, revoked_tokens, clock
        ),
        tokens,
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        yield
        if pool is not None:
            pool.close()

    app = FastAPI(title="Reto API", version="1", lifespan=lifespan)
    register_error_handlers(app)
    app.include_router(build_session_router(session_controller))
    app.include_router(build_employee_router(employee_controller))
    app.include_router(build_attendance_router(attendance_controller))
    app.include_router(build_capacitation_router(capacitation_controller))
    return app

