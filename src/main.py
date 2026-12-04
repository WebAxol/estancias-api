"""Composition root. Run from the repository root: `uvicorn --factory src.main:create_app`.

Environment variables:
  JWT_SECRET                  required, signing key for access tokens, at least 32 characters
  JWT_TTL_MINUTES             optional, default 60
  POSTGRES_DB                 required, database name. Same variable names as ../db/.env
  POSTGRES_USER               required
  POSTGRES_PASSWORD           required
  POSTGRES_HOST               optional, default localhost
  POSTGRES_PORT               optional, default 5432
  DB_POOL_MAX_SIZE            optional, default 10
  The report exports use their own pool of 2 connections, so they cannot starve other requests.
  SYNC_MAX_ITEMS              optional, default 500, maximum items of one POST /sync
  LATE_GRACE_MINUTES          optional, default 10, grace before a self check-in counts as LATE
  BOOTSTRAP_ADMIN_EMAIL       optional, creates a first employee if that email does not exist yet
  BOOTSTRAP_ADMIN_PASSWORD    required when BOOTSTRAP_ADMIN_EMAIL is set
  BOOTSTRAP_ADMIN_ROLE_ID     optional, default 1
  BOOTSTRAP_SUBSIDIARY_ID     optional, default 1
  METRICS_ENABLED             optional, default "true", enable Prometheus metrics collection
"""
import os
from contextlib import asynccontextmanager
from datetime import timedelta

from fastapi import FastAPI
from psycopg.conninfo import make_conninfo
from psycopg_pool import ConnectionPool

from src.application.attendance.coverage.coverage_usecase import CoverageUseCase
from src.application.attendance.history.history_usecase import AttendanceHistoryUseCase
from src.application.attendance.list.list_usecase import ListAttendanceUseCase
from src.application.attendance.exit.exit_usecase import ExitAttendanceUseCase
from src.application.attendance.me.arrive.arrive_usecase import ArriveSelfUseCase
from src.application.attendance.me.exit.exit_usecase import ExitSelfUseCase
from src.application.attendance.me.list.list_usecase import ListMyAttendanceUseCase
from src.application.attendance.record.record_usecase import RecordAttendanceUseCase
from src.application.capacitation.assign.assign_usecase import (
    AssignCapacitationUseCase,
)
from src.application.capacitation.assignment.list.list_usecase import (
    ListAssignmentsUseCase,
)
from src.application.capacitation.create.create_usecase import (
    CreateCapacitationUseCase,
)
from src.application.capacitation.get.get_usecase import GetCapacitationUseCase
from src.application.capacitation.list.list_usecase import ListCapacitationsUseCase
from src.application.capacitation.me.complete.complete_usecase import (
    CompleteMyAssignmentUseCase,
)
from src.application.capacitation.me.get.get_usecase import GetMyAssignmentUseCase
from src.application.capacitation.me.list.list_usecase import ListMyAssignmentsUseCase
from src.application.catalog.list.list_usecase import ListCatalogUseCase
from src.application.coordinator.incidents.incidents_usecase import (
    CoordinatorIncidentsUseCase,
)
from src.application.coordinator.list.list_usecase import ListCoordinatorsUseCase
from src.application.incident.list.list_usecase import ListIncidentsUseCase
from src.application.incident.record.record_usecase import RecordIncidentUseCase
from src.application.employee.schedule.read.read_usecase import ReadMyScheduleUseCase
from src.application.employee.get.get_usecase import GetEmployeeUseCase
from src.application.employee.list.list_usecase import ListEmployeesUseCase
from src.application.employee.register.register_usecase import RegisterEmployeeUseCase
from src.application.employee.update.update_usecase import UpdateEmployeeUseCase
from src.application.employee.terminate.terminate_usecase import TerminateEmployeeUseCase
from src.application.employee.reinstate.reinstate_usecase import ReinstateEmployeeUseCase
from src.application.employee.password.change.change_usecase import ChangePasswordUseCase
from src.application.employee.permission.override.override_usecase import (
    OverrideDeniedPermissionsUseCase,
)
from src.application.subsidiary.get.get_usecase import GetSubsidiaryUseCase
from src.application.subsidiary.list.list_usecase import ListSubsidiariesUseCase
from src.application.subsidiary.rooms.create.create_usecase import CreateRoomUseCase
from src.application.subsidiary.rooms.list.list_usecase import ListRoomsUseCase
from src.application.subsidiary.rooms.update.update_usecase import UpdateRoomUseCase
from src.application.report.absences.absences_usecase import AbsencesReportUseCase
from src.application.report.attendance.attendance_usecase import AttendanceReportUseCase
from src.application.report.general.general_usecase import GeneralReportUseCase
from src.application.report.incidents.incidents_usecase import IncidentsReportUseCase
from src.application.report.personnel_changes.personnel_changes_usecase import (
    PersonnelChangesReportUseCase,
)
from src.application.report.turnover.turnover_usecase import TurnoverReportUseCase
from src.application.session.login.login_usecase import LoginUseCase
from src.application.session.logout.logout_usecase import LogoutUseCase
from src.application.session.profile.profile_usecase import ProfileUseCase
from src.application.session.authenticate.authenticate_usecase import AuthenticateUseCase
from src.domain.models.employee import Employee
from src.infrastructure.clock.system_clock import SystemClock
from src.infrastructure.controllers.attendance_http import AttendanceController
from src.infrastructure.controllers.capacitation_http import CapacitationController
from src.infrastructure.controllers.catalog_http import CatalogController
from src.infrastructure.controllers.employee_http import EmployeeController
from src.infrastructure.controllers.http_errors import register_error_handlers
from src.infrastructure.controllers.coordinator_http import CoordinatorController
from src.infrastructure.controllers.incident_http import IncidentController
from src.infrastructure.controllers.report_http import ReportController
from src.infrastructure.controllers.session_http import SessionController
from src.infrastructure.controllers.subsidiary_http import SubsidiaryController
from src.infrastructure.controllers.sync_http import SyncController
from src.infrastructure.repository.postgres_attendance_query import PostgresAttendanceQuery
from src.infrastructure.repository.postgres_attendance_repository import (
    PostgresAttendanceRepository,
)
from src.infrastructure.repository.postgres_capacitation_repository import (
    PostgresCapacitationRepository,
)
from src.infrastructure.repository.postgres_catalog_query import PostgresCatalogQuery
from src.infrastructure.repository.postgres_employee_capacitation_repository import (
    PostgresEmployeeCapacitationRepository,
)
from src.infrastructure.repository.postgres_employee_repository import (
    PostgresEmployeeRepository,
)
from src.infrastructure.repository.postgres_coordinator_query import (
    PostgresCoordinatorQuery,
)
from src.infrastructure.repository.postgres_denied_permission_repository import (
    PostgresDeniedPermissionRepository,
)
from src.infrastructure.repository.postgres_incident_query import PostgresIncidentQuery
from src.infrastructure.repository.postgres_incident_repository import (
    PostgresIncidentRepository,
)
from src.infrastructure.repository.postgres_incident_type_repository import (
    PostgresIncidentTypeRepository,
)
from src.infrastructure.routes.attendance import build_attendance_router, build_coverage_router
from src.infrastructure.routes.capacitation import build_capacitation_router
from src.infrastructure.routes.catalog import build_catalog_router
from src.infrastructure.routes.employee import build_employee_router
from src.infrastructure.routes.coordinator import build_coordinator_router
from src.infrastructure.routes.incident import build_incident_router
from src.infrastructure.routes.report import build_report_router
from src.infrastructure.routes.session import build_session_router
from src.infrastructure.routes.subsidiary import build_subsidiary_router
from src.infrastructure.routes.sync import build_sync_router
from src.infrastructure.routes.metrics import build_metrics_router
from src.infrastructure.repository.postgres_login_attempt_repository import (
    PostgresLoginAttemptRepository,
)
from src.infrastructure.repository.postgres_manager_query import PostgresManagerQuery
from src.infrastructure.repository.postgres_report_query import PostgresReportQuery
from src.infrastructure.repository.postgres_role_repository import PostgresRoleRepository
from src.infrastructure.repository.postgres_subsidiary_repository import (
    PostgresSubsidiaryRepository,
)
from src.infrastructure.repository.postgres_schedule_repository import (
    PostgresScheduleRepository,
)
from src.infrastructure.security.bcrypt_password_hasher import BcryptPasswordHasher
from src.infrastructure.tokens.jwt_token_issuer import JwtTokenIssuer
from src.infrastructure.tokens.postgres_revoked_token_cache import (
    PostgresRevokedTokenCache,
)
from src.infrastructure.metrics.prometheus_metrics import MetricsCollector
from src.infrastructure.metrics.metrics_middleware import MetricsMiddleware


MIN_JWT_SECRET_LENGTH = 32
EXPORT_POOL_SIZE = 2


def create_app(env: dict[str, str] | None = None) -> FastAPI:
    env = dict(os.environ) if env is None else env

    secret = env.get("JWT_SECRET")
    if not secret:
        raise RuntimeError("JWT_SECRET environment variable is required")
    if len(secret) < MIN_JWT_SECRET_LENGTH:
        raise RuntimeError(f"JWT_SECRET must have at least {MIN_JWT_SECRET_LENGTH} characters")
    ttl = timedelta(minutes=int(env.get("JWT_TTL_MINUTES", "60")))
    clock = SystemClock()
    hasher = BcryptPasswordHasher()
    database, user, password = (env.get(k) for k in ("POSTGRES_DB", "POSTGRES_USER", "POSTGRES_PASSWORD"))
    if not database or not user or not password:
        raise RuntimeError("POSTGRES_DB, POSTGRES_USER and POSTGRES_PASSWORD are required")
    conninfo = make_conninfo(
        host=env.get("POSTGRES_HOST", "localhost"),
        port=env.get("POSTGRES_PORT", "5432"),
        dbname=database,
        user=user,
        password=password,
    )
    pool = ConnectionPool(
        conninfo,
        min_size=1,
        max_size=int(env.get("DB_POOL_MAX_SIZE", "10")),
        open=False,
    )
    pool.open(wait=True, timeout=10)  # fail fast when the database is unreachable
    export_pool = ConnectionPool(conninfo, min_size=1, max_size=EXPORT_POOL_SIZE, open=False)
    export_pool.open(wait=True, timeout=10)
    employees = PostgresEmployeeRepository(pool)
    attendances = PostgresAttendanceRepository(pool)
    capacitations = PostgresCapacitationRepository(pool)
    assignments = PostgresEmployeeCapacitationRepository(pool)
    revoked_tokens = PostgresRevokedTokenCache(pool, clock)
    tokens = JwtTokenIssuer(secret, ttl, clock)
    roles = PostgresRoleRepository(pool)
    subsidiaries = PostgresSubsidiaryRepository(pool)
    schedules = PostgresScheduleRepository(pool)
    login_attempts = PostgresLoginAttemptRepository(pool, clock)
    denied_permissions = PostgresDeniedPermissionRepository(pool)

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
                ),
                None,
            )

    authenticator = AuthenticateUseCase(tokens, revoked_tokens, employees, clock)
    session_controller = SessionController(
        LoginUseCase(
            employees,
            roles,
            login_attempts,
            hasher,
            tokens,
            clock,
            subsidiaries,
            denied_permissions,
            max_failures=int(env.get("LOGIN_MAX_FAILURES", "5")),
            lock_minutes=int(env.get("LOGIN_LOCK_MINUTES", "15")),
        ),
        LogoutUseCase(revoked_tokens),
        ProfileUseCase(employees, subsidiaries),
        authenticator,
        tokens,
    )
    employee_controller = EmployeeController(
        RegisterEmployeeUseCase(employees, roles, subsidiaries, hasher),
        ListEmployeesUseCase(employees, subsidiaries, roles, denied_permissions),
        GetEmployeeUseCase(employees),
        UpdateEmployeeUseCase(employees, roles, subsidiaries),
        tokens,
        ChangePasswordUseCase(employees, hasher, revoked_tokens),
        authenticator,
        TerminateEmployeeUseCase(employees),
        ReinstateEmployeeUseCase(employees),
        ReadMyScheduleUseCase(employees, schedules),
        OverrideDeniedPermissionsUseCase(employees, roles, denied_permissions),
    )
    catalog_controller = CatalogController(
        ListCatalogUseCase(PostgresCatalogQuery(pool), schedules), authenticator
    )

    attendance_query = PostgresAttendanceQuery(pool)
    record_attendance = RecordAttendanceUseCase(employees, subsidiaries, attendances, clock)
    arrive_self = ArriveSelfUseCase(
        employees,
        subsidiaries,
        schedules,
        attendances,
        clock,
        late_grace=timedelta(minutes=int(env.get("LATE_GRACE_MINUTES", "10"))),
    )
    exit_self = ExitSelfUseCase(employees, subsidiaries, attendances, clock)
    exit_group = ExitAttendanceUseCase(employees, subsidiaries, attendances, clock)
    attendance_controller = AttendanceController(
        record_attendance,
        ListAttendanceUseCase(attendance_query, subsidiaries),
        tokens,
        arrive_self,
        exit_self,
        ListMyAttendanceUseCase(employees, subsidiaries, attendances, clock),
        authenticator,
        exit_group,
        AttendanceHistoryUseCase(attendance_query, subsidiaries),
        CoverageUseCase(attendance_query, subsidiaries),
    )
    record_incident = RecordIncidentUseCase(
        employees, PostgresIncidentTypeRepository(pool), PostgresIncidentRepository(pool), clock
    )
    incident_query = PostgresIncidentQuery(pool)
    incident_controller = IncidentController(
        record_incident,
        ListIncidentsUseCase(incident_query, subsidiaries),
        authenticator,
    )
    coordinator_controller = CoordinatorController(
        ListCoordinatorsUseCase(PostgresCoordinatorQuery(pool), subsidiaries),
        CoordinatorIncidentsUseCase(employees, incident_query),
        authenticator,
    )
    sync_controller = SyncController(
        record_attendance,
        arrive_self,
        exit_self,
        exit_group,
        record_incident,
        authenticator,
        max_items=int(env.get("SYNC_MAX_ITEMS", "500")),
    )
    capacitation_controller = CapacitationController(
        CreateCapacitationUseCase(subsidiaries, capacitations, clock),
        AssignCapacitationUseCase(employees, capacitations, assignments, clock),
        ListCapacitationsUseCase(capacitations, subsidiaries),
        GetCapacitationUseCase(capacitations, employees),
        ListAssignmentsUseCase(assignments, subsidiaries, clock),
        ListMyAssignmentsUseCase(assignments, clock),
        GetMyAssignmentUseCase(assignments, clock),
        CompleteMyAssignmentUseCase(assignments, clock),
        authenticator,
    )

    manager_query = PostgresManagerQuery(pool)
    subsidiary_controller = SubsidiaryController(
        ListSubsidiariesUseCase(subsidiaries, manager_query),
        GetSubsidiaryUseCase(subsidiaries, manager_query),
        ListRoomsUseCase(subsidiaries),
        CreateRoomUseCase(subsidiaries),
        UpdateRoomUseCase(subsidiaries),
        authenticator,
    )

    report_query = PostgresReportQuery(export_pool)
    report_controller = ReportController(
        TurnoverReportUseCase(report_query, subsidiaries, clock),
        AttendanceReportUseCase(report_query, subsidiaries),
        AbsencesReportUseCase(report_query, subsidiaries),
        IncidentsReportUseCase(report_query, subsidiaries),
        PersonnelChangesReportUseCase(report_query, subsidiaries),
        GeneralReportUseCase(report_query, subsidiaries),
        authenticator,
    )
    
    # Metrics configuration - conditionally enabled via METRICS_ENABLED environment variable
    metrics_enabled = env.get("METRICS_ENABLED", "true").lower() == "true"
    metrics_collector = MetricsCollector() if metrics_enabled else None
    
    @asynccontextmanager
    async def lifespan(_: FastAPI):
        yield
        pool.close()
        export_pool.close()

    app = FastAPI(title="Reto API", version="1", lifespan=lifespan)
    register_error_handlers(app)
    app.include_router(build_session_router(session_controller))
    app.include_router(build_employee_router(employee_controller))
    app.include_router(build_catalog_router(catalog_controller))
    app.include_router(build_attendance_router(attendance_controller))
    app.include_router(build_coverage_router(attendance_controller))
    app.include_router(build_incident_router(incident_controller))
    app.include_router(build_coordinator_router(coordinator_controller))
    app.include_router(build_sync_router(sync_controller))
    app.include_router(build_capacitation_router(capacitation_controller))
    app.include_router(build_subsidiary_router(subsidiary_controller))
    app.include_router(build_report_router(report_controller))
    
    # Register metrics endpoint and middleware when enabled
    # Middleware MUST be registered LAST so it executes FIRST in the middleware chain
    if metrics_enabled:
        app.include_router(build_metrics_router(metrics_collector))
        app.add_middleware(MetricsMiddleware, collector=metrics_collector)
    
    return app

