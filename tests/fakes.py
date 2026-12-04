"""In-memory fakes of the domain ports, shared by use case tests."""
from __future__ import annotations
from datetime import datetime, timedelta, timezone

from dataclasses import replace

from src.domain.models.capacitation import Capacitation
from src.domain.models.capacitation_view import AssignmentView, CapacitationView
from src.domain.models.employee import Employee, RecordMetadata
from src.domain.models.employee_capacitation import EmployeeCapacitation
from src.domain.models.attendance_entry import AttendanceStatus, AttendanceEntry
from src.domain.models.incident import Incident
from src.domain.models.incident_type import IncidentType
from src.domain.models.principal import Principal
from src.domain.models.role import Role
from src.domain.models.role_name import RoleName
from src.domain.models.session import IssuedSession, Session
from src.domain.ports.attendance_query import AttendanceQuery
from src.domain.ports.attendance_repository import AttendanceRepository
from src.domain.models.catalog import CatalogItem, CatalogKind
from src.domain.ports.catalog_query import CatalogQuery
from src.domain.ports.capacitation_repository import CapacitationRepository
from src.domain.ports.clock import Clock
from src.domain.ports.employee_capacitation_repository import (
    EmployeeCapacitationRepository,
)
from src.domain.ports.denied_permission_repository import DeniedPermissionRepository
from src.domain.models.employee_view import (
    EmployeeFilter,
    EmployeeSessionState,
    EmployeeView,
)
from src.domain.models.paging import Page, PageResult
from src.domain.ports.employee_repository import EmployeeRepository
from src.domain.models.coordinator_summary import CoordinatorSummary
from src.domain.ports.coordinator_query import CoordinatorQuery
from src.domain.ports.incident_query import IncidentQuery
from src.domain.ports.report_query import ReportQuery
from src.domain.ports.incident_repository import IncidentRepository
from src.domain.ports.incident_type_repository import IncidentTypeRepository
from src.domain.ports.password_hasher import PasswordHasher
from src.domain.ports.login_attempt_repository import LoginAttemptRepository
from src.domain.ports.role_repository import RoleRepository
from src.domain.ports.revoked_token_cache import RevokedTokenCache
from src.application.errors import (
    AttendanceAlreadyRecordedError,
    ClientUuidConflictError,
    RoomNameTakenError,
)
from src.domain.models.access import Scope
from src.domain.models.subsidiary import Room, RoomView, Subsidiary
from src.domain.ports.subsidiary_repository import SubsidiaryRepository
from src.domain.models.manager_summary import ManagerSummary
from src.domain.ports.manager_query import ManagerQueryPort
from src.domain.models.employee import Schedule
from src.domain.ports.schedule_repository import ScheduleRepository
from src.domain.models.token_claims import TokenClaims
from src.domain.ports.token_issuer import TokenIssuer

NOW = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)


class FakeEmployeeRepository(EmployeeRepository):
    def __init__(self, *employees: Employee) -> None:
        self._by_email = {e.email: e for e in employees}
        self.saved: list[Employee] = []
        self.session_states: dict[int, EmployeeSessionState] = {}
        self.updated: list[Employee] = []
        self.actors: list[int | None] = []
        self.aliases: dict[tuple[int, int], str] = {}

    def find_by_email(self, email: str) -> Employee | None:
        return next(
            (e for k, e in self._by_email.items() if k.lower() == email.lower()), None
        )

    def find_session_state(self, employee_id: int) -> EmployeeSessionState | None:
        """Explicit state set by a test, else derived from the stored employee."""
        if employee_id in self.session_states:
            return self.session_states[employee_id]
        found = self.find_by_id(employee_id)
        if found is None:
            return None
        return EmployeeSessionState(
            room_id=found.room_id,
            subsidiary_id=found.subsidiary_id,
            terminated_at=found.terminated_at,
            last_change_at=None,
        )

    def find_by_id(self, employee_id: int) -> Employee | None:
        return next(
            (e for e in self._by_email.values() if e.id == employee_id), None
        )

    def list_by_subsidiary(self, subsidiary_id: int) -> list[Employee]:
        return [
            e for e in self._by_email.values() if e.subsidiary_id == subsidiary_id
        ]

    def list_by_room(self, room_id: int) -> list[Employee]:
        return [e for e in self._by_email.values() if e.room_id == room_id]

    def save(self, employee: Employee, actor_id: int | None = None) -> Employee:
        employee.id = 100 + len(self.saved)
        self._by_email[employee.email] = employee
        self.saved.append(employee)
        self.actors.append(actor_id)
        return employee

    def update(self, employee: Employee, actor_id: int | None = None) -> None:
        stale = [k for k, e in self._by_email.items() if e.id == employee.id]
        for key in stale:
            del self._by_email[key]
        self._by_email[employee.email] = employee
        self.updated.append(employee)
        self.actors.append(actor_id)

    def find_view(self, employee_id: int) -> EmployeeView | None:
        found = self.find_by_id(employee_id)
        if found is None:
            return None
        role_name = next(
            (n for n, rid in ROLE_IDS.items() if rid == found.role_id), RoleName.EMPLOYEE
        )
        return EmployeeView(
            employee=found,
            role_name=role_name,
            role_alias=self.aliases.get((found.subsidiary_id, found.role_id)),
            personnel_type_name=f"type-{found.personnel_type_id}",
        )

    def list_by_ids(self, employee_ids: list[int]) -> list[Employee]:
        wanted = set(employee_ids)
        return sorted(
            (e for e in self._by_email.values() if e.id in wanted), key=lambda e: e.id
        )

    def list_views(self, filter: EmployeeFilter, page: Page) -> PageResult[EmployeeView]:
        scope = filter.scope
        room_id = scope.room_id if scope.room_id is not None else filter.room_id
        matches = [
            e
            for e in sorted(self._by_email.values(), key=lambda e: e.id)
            if (scope.subsidiary_id is None or e.subsidiary_id == scope.subsidiary_id)
            and (room_id is None or e.room_id == room_id)
            and (filter.personnel_type_id is None
                 or e.personnel_type_id == filter.personnel_type_id)
            and (filter.role_id is None or e.role_id == filter.role_id)
            and (filter.active is None
                 or (e.terminated_at is None) == filter.active)
        ]
        chosen = matches[page.offset:page.offset + page.limit]
        return PageResult(
            items=tuple(self.find_view(e.id) for e in chosen),
            total=len(matches),
            page=page,
        )

    def update_password(self, employee_id: int, password_hash: str) -> None:
        self.find_by_id(employee_id).password_hash = password_hash


class FakeAttendanceRepository(AttendanceRepository):
    """Enforces the unique rules of the database: one arrival and one exit per
    employee and work date, and unique `client_uuid`. `save_all` is all or nothing."""

    def __init__(self, *attendances: AttendanceEntry) -> None:
        self.items: list[AttendanceEntry] = list(attendances)
        self.save_calls = 0

    def list_by_employees_on_day(self, employee_ids, work_date):
        wanted = set(employee_ids)
        return [
            a for a in self.items
            if a.employee_id in wanted and a.work_date == work_date
        ]

    def find_by_client_uuids(self, uuids):
        wanted = set(uuids)
        return [a for a in self.items if a.client_uuid in wanted]

    def save_all(self, attendances):
        self.save_calls += 1
        taken = {
            (a.employee_id, a.work_date, a.status is AttendanceStatus.EXITED)
            for a in self.items
        }
        uuids = {a.client_uuid for a in self.items if a.client_uuid is not None}
        stored = []
        for i, a in enumerate(attendances):
            key = (a.employee_id, a.work_date, a.status is AttendanceStatus.EXITED)
            if key in taken:
                raise AttendanceAlreadyRecordedError()
            if a.client_uuid is not None and a.client_uuid in uuids:
                raise ClientUuidConflictError()
            taken.add(key)
            if a.client_uuid is not None:
                uuids.add(a.client_uuid)
            stored.append(replace(a, id=500 + len(self.items) + i))
        self.items.extend(stored)
        return stored


class FakeAttendanceQuery(AttendanceQuery):
    """Returns the lists it is given and records the arguments of each call."""

    def __init__(self, sheets=(), history=(), coverage=()) -> None:
        self.sheets = list(sheets)
        self.history_rows = list(history)
        self.coverage_rows = list(coverage)
        self.calls: list[tuple] = []

    def day_sheet(self, scope, work_date):
        self.calls.append(("day_sheet", scope, work_date))
        return list(self.sheets)

    def history(self, filter, page):
        self.calls.append(("history", filter, page))
        chosen = self.history_rows[page.offset:page.offset + page.limit]
        return PageResult(
            items=tuple(chosen), total=len(self.history_rows), page=page
        )

    def coverage(self, scope, work_date):
        self.calls.append(("coverage", scope, work_date))
        return list(self.coverage_rows)


class FakeCapacitationRepository(CapacitationRepository):
    def __init__(self, *existing: Capacitation, creator_names: dict | None = None) -> None:
        self.existing = {c.id: c for c in existing}
        self.saved: list[Capacitation] = []
        self.creator_names = creator_names or {}

    def find_by_id(self, capacitation_id: int) -> Capacitation | None:
        return self.existing.get(capacitation_id) or next(
            (c for c in self.saved if c.id == capacitation_id), None
        )

    def save(self, capacitation: Capacitation) -> Capacitation:
        stored = replace(capacitation, id=300 + len(self.saved))
        self.saved.append(stored)
        return stored

    def list(self, scope):
        def visible(c):
            return (
                scope.subsidiary_id is None
                or c.subsidiary_id == scope.subsidiary_id
                or (scope.include_foundation and c.subsidiary_id == 0)
            )

        return [
            CapacitationView(c, self.creator_names.get(c.metadata.created_by))
            for c in sorted([*self.existing.values(), *self.saved], key=lambda c: c.id)
            if visible(c)
        ]


class FakeEmployeeCapacitationRepository(EmployeeCapacitationRepository):
    """In memory assignments. `employees` and `capacitations` feed the views."""

    def __init__(
        self,
        *assignments: EmployeeCapacitation,
        employees=(),
        capacitations=(),
    ) -> None:
        self.items: list[EmployeeCapacitation] = list(assignments)
        self.saved: list[EmployeeCapacitation] = []
        self._employees = {e.id: e for e in employees}
        self._capacitations = {c.id: c for c in capacitations}

    def find_pending(self, employee_id, capacitation_id):
        return next(
            (
                a
                for a in self.items
                if a.employee_id == employee_id
                and a.capacitation_id == capacitation_id
                and a.is_pending
            ),
            None,
        )

    def find_by_id(self, assignment_id):
        return next((a for a in self.items if a.id == assignment_id), None)

    def save(self, assignment: EmployeeCapacitation) -> EmployeeCapacitation:
        stored = replace(assignment, id=700 + len(self.items))
        self.items.append(stored)
        self.saved.append(stored)
        return stored

    def complete(self, assignment_id, at):
        current = self.find_by_id(assignment_id)
        if current is None or not current.is_pending:
            return None
        done = replace(current, is_pending=False, accredited_at=at)
        self.items[self.items.index(current)] = done
        return done

    def _view(self, assignment, today):
        course = self._capacitations[assignment.capacitation_id]
        return AssignmentView(
            assignment=assignment,
            employee_name=self._employees[assignment.employee_id].name,
            capacitation_name=course.name,
            course_due_at=course.due_at,
            overdue=assignment.overdue(today, course.due_at),
        )

    def list_for_employee(self, employee_id, pending_only, today):
        return [
            self._view(a, today)
            for a in sorted(self.items, key=lambda a: a.id or 0)
            if a.employee_id == employee_id and (a.is_pending or not pending_only)
        ]

    def list(self, filter, page):
        def keep(view):
            a = view.assignment
            site = self._employees[a.employee_id].subsidiary_id
            return (
                filter.scope.subsidiary_id in (None, site)
                and filter.subsidiary_id in (None, site)
                and filter.capacitation_id in (None, a.capacitation_id)
                and filter.employee_id in (None, a.employee_id)
                and filter.is_pending in (None, a.is_pending)
                and filter.overdue in (None, view.overdue)
            )

        views = [
            v
            for v in (
                self._view(a, filter.today)
                for a in sorted(self.items, key=lambda a: a.id or 0)
            )
            if keep(v)
        ]
        chosen = views[page.offset:page.offset + page.limit]
        return PageResult(items=tuple(chosen), total=len(views), page=page)


class FakeIncidentTypeRepository(IncidentTypeRepository):
    def __init__(self, *existing: IncidentType) -> None:
        self.existing = {t.id: t for t in existing}

    def find_by_id(self, incident_type_id: int) -> IncidentType | None:
        return self.existing.get(incident_type_id)


class FakeIncidentRepository(IncidentRepository):
    def __init__(self, *existing: Incident) -> None:
        self.existing: list[Incident] = list(existing)
        self.saved: list[Incident] = []


    def find_by_client_uuid(self, client_uuid) -> Incident | None:
        return next(
            (
                i
                for i in self.existing + self.saved
                if i.client_uuid is not None and i.client_uuid == client_uuid
            ),
            None,
        )

    def save(self, incident: Incident) -> Incident:
        if incident.client_uuid is not None and self.find_by_client_uuid(
            incident.client_uuid
        ):
            raise ClientUuidConflictError()
        stored = replace(incident, id=900 + len(self.saved))
        self.saved.append(stored)
        return stored


class FakeIncidentQuery(IncidentQuery):
    """Returns the views it is given and records the arguments of each call."""

    def __init__(self, views=()) -> None:
        self.views = list(views)
        self.calls: list[tuple] = []

    def list(self, filter, page):
        self.calls.append((filter, page))
        chosen = self.views[page.offset:page.offset + page.limit]
        return PageResult(items=tuple(chosen), total=len(self.views), page=page)


class FakeCoordinatorQuery(CoordinatorQuery):
    """Returns the summaries it is given and records the arguments of each call."""
    def __init__(self, summaries=()) -> None:
        self.summaries = list(summaries)
        self.calls: list[tuple] = []
    def list(self, scope, page):
        self.calls.append((scope, page))
        chosen = [
            s for s in self.summaries
            if scope.subsidiary_id is None
            or s.employee.employee.subsidiary_id == scope.subsidiary_id
        ]
        return PageResult(
            items=tuple(chosen[page.offset:page.offset + page.limit]),
            total=len(chosen),
            page=page,
        )
class FakePasswordHasher(PasswordHasher):
    """Treats `hashed:<plain>` as the hash of `<plain>`."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def verify(self, plain_password: str, password_hash: str) -> bool:
        self.calls.append((plain_password, password_hash))
        return password_hash == f"hashed:{plain_password}"

    def hash(self, plain_password: str) -> str:
        return f"hashed:{plain_password}"


class FakeLoginAttemptRepository(LoginAttemptRepository):
    def __init__(self) -> None:
        self.attempts: list[tuple[str, datetime, bool]] = []

    def record(self, email: str, at: datetime, succeeded: bool) -> None:
        self.attempts.append((email.lower(), at, succeeded))

    def recent_failures(self, email: str, since: datetime) -> int:
        mine = [a for a in self.attempts if a[0] == email.lower()]
        last_ok = max((a[1] for a in mine if a[2]), default=None)
        return sum(
            1 for _, at, ok in mine
            if not ok and at > since and (last_ok is None or at > last_ok)
        )


class FakeRoleRepository(RoleRepository):
    """Roles 1..4 with the default permissions of requirements 3.1."""
    def find_by_id(self, role_id: int) -> Role | None:
        for name, rid in ROLE_IDS.items():
            if rid == role_id:
                return Role(id=rid, name=name)
        return None
    def permissions_for(self, role_id: int) -> frozenset[str]:
        role = self.find_by_id(role_id)
        return DEFAULT_PERMISSIONS[role.name] if role else frozenset()
    def overridable_permissions_for(self, role_id: int) -> frozenset[str]:
        role = self.find_by_id(role_id)
        return DEFAULT_OVERRIDABLE_PERMISSIONS[role.name] if role else frozenset()
class FakeSubsidiaryRepository(SubsidiaryRepository):
    def __init__(self, subsidiaries=(1, 2), rooms=((1, 1), (2, 2)), employees=None) -> None:
        """`subsidiaries` are ids; `rooms` are (room_id, subsidiary_id) pairs.
        `employees` (optional) is an EmployeeRepository used to count assigned employees."""
        self._subsidiaries = {i: Subsidiary(i, f"S{i}", "America/Mexico_City") for i in subsidiaries}
        self._rooms = {r: Room(r, s, f"R{r}") for r, s in rooms}
        self._employees = employees
        self._next_room_id = max(self._rooms, default=0) + 1

    def find_by_id(self, subsidiary_id: int) -> Subsidiary | None:
        return self._subsidiaries.get(subsidiary_id)

    def list(self, scope: Scope) -> list[Subsidiary]:
        return [
            s for i, s in sorted(self._subsidiaries.items())
            if i > 0 and (scope.subsidiary_id is None or i == scope.subsidiary_id)
        ]

    def find_room(self, room_id: int) -> Room | None:
        return self._rooms.get(room_id)

    def list_rooms(self, scope: Scope) -> list[RoomView]:
        return [
            RoomView(room=r, assigned_count=self._count(r.id))
            for i, r in sorted(self._rooms.items())
            if i > 0 and r.subsidiary_id > 0
            and (scope.subsidiary_id is None or r.subsidiary_id == scope.subsidiary_id)
            and (scope.room_id is None or i == scope.room_id)
        ]

    def save_room(self, room: Room, actor_id: int | None) -> Room:
        self._check_name(room)
        saved = Room(self._next_room_id, room.subsidiary_id, room.name, room.required_personal)
        self._rooms[saved.id] = saved
        self._next_room_id += 1
        return saved

    def update_room(self, room: Room, actor_id: int | None) -> None:
        self._check_name(room)
        current = self._rooms[room.id]
        self._rooms[room.id] = Room(
            room.id, current.subsidiary_id, room.name, room.required_personal
        )

    def _check_name(self, room: Room) -> None:
        for other in self._rooms.values():
            if (other.subsidiary_id == room.subsidiary_id and other.name == room.name
                    and other.id != room.id):
                raise RoomNameTakenError()

    def _count(self, room_id: int) -> int:
        if self._employees is None:
            return 0
        return len(
            [e for e in self._employees.list_by_room(room_id) if e.terminated_at is None]
        )


class FakeManagerQuery(ManagerQueryPort):
    """Returns managers from an in-memory dict and records each call."""

    def __init__(self, managers: dict[int, ManagerSummary] | None = None) -> None:
        self.managers = dict(managers or {})
        self.calls = 0
        self.received: list[list[int]] = []

    def find_managers(self, subsidiary_ids: list[int]) -> dict[int, ManagerSummary]:
        self.calls += 1
        self.received.append(list(subsidiary_ids))
        return {i: self.managers[i] for i in subsidiary_ids if i in self.managers}


class FakeScheduleRepository(ScheduleRepository):
    def __init__(self, *schedules: Schedule) -> None:
        self._schedules = {s.id: s for s in schedules}

    def find_by_id(self, schedule_id: int) -> Schedule | None:
        return self._schedules.get(schedule_id)
    def list_all(self) -> list[Schedule]:
        return sorted(
            (s for s in self._schedules.values() if s.metadata.active), key=lambda s: s.id
        )
class FakeCatalogQuery(CatalogQuery):
    def __init__(self, items: dict | None = None) -> None:
        self._items = items or {}
    def list(self, kind: CatalogKind) -> list[CatalogItem]:
        return list(self._items.get(kind, []))


class FakeClock(Clock):
    def __init__(self, now: datetime = NOW) -> None:
        self._now = now

    def now(self) -> datetime:
        return self._now


class FakeTokenIssuer(TokenIssuer):
    def __init__(self) -> None:
        self.calls: list[TokenClaims] = []

    def issue(self, claims: TokenClaims) -> IssuedSession:
        self.calls.append(claims)
        session = Session(
            employee_id=claims.employee_id,
            role_id=claims.role_id,
            role_name=claims.role_name,
            subsidiary_id=claims.subsidiary_id,
            permissions=claims.permissions,
            token_id=f"token-{len(self.calls)}",
            issued_at=NOW,
            expires_at=NOW + timedelta(hours=1),
        )
        return IssuedSession(session=session, access_token=f"jwt-{session.token_id}")

    def verify(self, access_token: str) -> Session:
        raise NotImplementedError


class FakeRevokedTokenCache(RevokedTokenCache):
    def __init__(self) -> None:
        self.revoked: dict[str, datetime] = {}
        self.revoked_by: dict[str, int] = {}

    def revoke(self, token_id: str, employee_id: int, expires_at: datetime) -> None:
        self.revoked[token_id] = expires_at
        self.revoked_by[token_id] = employee_id

    def is_revoked(self, token_id: str) -> bool:
        return token_id in self.revoked


def make_employee(**overrides) -> Employee:
    data = dict(
        subsidiary_id=1,
        role_id=2,
        name="Ana",
        email="ana@example.com",
        password_hash="hashed:secret",
        id=10,
    )
    data.update(overrides)
    return Employee(**data)


def make_session(**overrides) -> Session:
    data = dict(
        employee_id=10,
        role_id=2,
        role_name=RoleName.COORDINATOR,
        subsidiary_id=1,
        permissions=frozenset(),
        token_id="token-1",
        issued_at=NOW,
        expires_at=NOW + timedelta(hours=1),
    )
    data.update(overrides)
    return Session(**data)


ROLE_IDS = {
    RoleName.EMPLOYEE: 1,
    RoleName.COORDINATOR: 2,
    RoleName.MANAGER: 3,
    RoleName.DIRECTOR: 4,
}

_ATTENDANCE_SELF = {"write.attendance.local"}
_COURSE_VIEWER_LOCAL = {
    "write.attendance.local",
    "read.attendance.local",
    "read.employee.local",
    "read.incident.local",
    "write.capacitation.local",
    "write.employee_capacitation.local",
    "read.capacitation.local",
    "read.employee_capacitation.local",
}

# Section 3.1 of the api-gap-closure requirements.
DEFAULT_PERMISSIONS: dict[RoleName, frozenset[str]] = {
    RoleName.EMPLOYEE: frozenset(_ATTENDANCE_SELF),
    RoleName.COORDINATOR: frozenset(_COURSE_VIEWER_LOCAL | {"write.incident.local"}),
    RoleName.MANAGER: frozenset(
        _COURSE_VIEWER_LOCAL
        | {
            "write.employee.local",
            "write.role_alias.local",
            "read.report.local",
            "read.coordinator.local",
        }
    ),
    RoleName.DIRECTOR: frozenset(
        {
            "read.attendance.global",
            "write.employee.global",
            "read.employee.global",
            "read.incident.global",
            "write.capacitation.global",
            "read.capacitation.global",
            "read.employee_capacitation.global",
            "read.report.global",
            "read.coordinator.global",
            "read.arco_request.global",
            "write.arco_request.global",
        }
    ),
}

# Requirements 11.5, 11.6 of the coordinator-permission-overrides spec.
DEFAULT_OVERRIDABLE_PERMISSIONS: dict[RoleName, frozenset[str]] = {
    RoleName.EMPLOYEE: frozenset(),
    RoleName.COORDINATOR: frozenset(
        {
            "read.attendance.local",
            "write.attendance.local",
            "write.incident.local",
            "write.capacitation.local",
        }
    ),
    RoleName.MANAGER: frozenset(),
    RoleName.DIRECTOR: frozenset(),
}


def make_principal(
    role: RoleName = RoleName.EMPLOYEE,
    permissions=None,
    subsidiary_id="default",
    room_id: int | None = None,
    **session_overrides,
) -> Principal:
    """A Principal with the default permissions of `role` (requirements 3.1).

    The Director has no subsidiary unless one is given explicitly.
    """
    if subsidiary_id == "default":
        subsidiary_id = None if role is RoleName.DIRECTOR else 1
    session = make_session(
        role_id=ROLE_IDS[role],
        role_name=role,
        subsidiary_id=subsidiary_id,
        permissions=frozenset(
            DEFAULT_PERMISSIONS[role] if permissions is None else permissions
        ),
        **session_overrides,
    )
    return Principal(session=session, room_id=room_id)


def make_attendance(
    employee_id=11, status=AttendanceStatus.ON_TIME, at=NOW, **overrides
) -> AttendanceEntry:
    metadata = RecordMetadata(
        created_by=10, lastly_updated_by=10, created_at=at, lastly_updated_at=at
    )
    if status is AttendanceStatus.ABSENT:
        overrides.setdefault("reason", "sick")
    overrides.setdefault("work_date", at.date())
    return AttendanceEntry(
        employee_id=employee_id,
        status=status,
        occurred_at=at,
        metadata=metadata,
        **overrides,
    )


def make_capacitation(id=3, **overrides) -> Capacitation:
    metadata = RecordMetadata(
        created_by=10, lastly_updated_by=10, created_at=NOW, lastly_updated_at=NOW
    )
    data = dict(
        name="Fire safety",
        description="Annual course",
        metadata=metadata,
        id=id,
        subsidiary_id=1,
    )
    data.update(overrides)
    return Capacitation(**data)


def make_incident(id=1, created_by=10, employee_ids=(11,), incident_type_id=2) -> Incident:
    metadata = RecordMetadata(
        created_by=created_by,
        lastly_updated_by=created_by,
        created_at=NOW,
        lastly_updated_at=NOW,
    )
    return Incident(
        incident_type_id=incident_type_id,
        employee_ids=tuple(employee_ids),
        metadata=metadata,
        id=id,
    )


class FakeReportQuery(ReportQuery):
    """Returns the rows it is given and records (method, scope, date_from, date_to) of each call."""

    def __init__(self, turnover=(), attendance=(), absences=(), incidents=(), personnel_changes=(), daily_counts=()) -> None:
        self._rows = {
            "turnover": list(turnover),
            "attendance": list(attendance),
            "absences": list(absences),
            "incidents": list(incidents),
            "personnel_changes": list(personnel_changes),
            "daily_counts": list(daily_counts),
        }
        self.calls: list[tuple] = []

    def _answer(self, kind, scope, date_from, date_to):
        self.calls.append((kind, scope, date_from, date_to))
        return list(self._rows[kind])

    def turnover(self, scope, date_from, date_to):
        return self._answer("turnover", scope, date_from, date_to)

    def attendance(self, scope, date_from, date_to):
        return iter(self._answer("attendance", scope, date_from, date_to))

    def absences(self, scope, date_from, date_to):
        return iter(self._answer("absences", scope, date_from, date_to))

    def incidents(self, scope, date_from, date_to):
        return iter(self._answer("incidents", scope, date_from, date_to))

    def personnel_changes(self, scope, date_from, date_to):
        return iter(self._answer("personnel_changes", scope, date_from, date_to))
    def daily_counts(self, scope, date_from, date_to):
        return self._answer("daily_counts", scope, date_from, date_to)


class FakeDeniedPermissionRepository(DeniedPermissionRepository):
    """In-memory Denied_Set per employee; records each call for assertions."""

    def __init__(
        self,
        denied: dict[int, frozenset[str]] | None = None,
        error: Exception | None = None,
    ) -> None:
        self._denied: dict[int, frozenset[str]] = {
            employee_id: frozenset(names) for employee_id, names in (denied or {}).items()
        }
        self._error = error
        self.denied_for_calls: list[int] = []
        self.denied_for_many_calls: list[list[int]] = []
        self.replace_calls: list[tuple[int, frozenset[str], int]] = []

    def denied_for(self, employee_id: int) -> frozenset[str]:
        self.denied_for_calls.append(employee_id)
        if self._error is not None:
            raise self._error
        return self._denied.get(employee_id, frozenset())

    def denied_for_many(self, employee_ids: list[int]) -> dict[int, frozenset[str]]:
        self.denied_for_many_calls.append(list(employee_ids))
        return {
            employee_id: self._denied[employee_id]
            for employee_id in employee_ids
            if self._denied.get(employee_id)
        }

    def replace(
        self, employee_id: int, permission_names: frozenset[str], actor_id: int
    ) -> None:
        self.replace_calls.append((employee_id, frozenset(permission_names), actor_id))
        if frozenset(permission_names):
            self._denied[employee_id] = frozenset(permission_names)
        else:
            self._denied.pop(employee_id, None)
